"""Gravity: safe tilt formula parser, SG/Plato conversion, calibration fit and the Grainfather payload."""

import ast
import json
import logging
import operator
from dataclasses import dataclass
from decimal import Decimal
from statistics import median
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:   # db.py imports the helpers below
    from .db import Database

log = logging.getLogger("ispindel.gravity")

MAX_FORMULA_CHARS = 500
# Same variable names as the iSpindel firmware formula (tilt in degrees, temp in device units).
VARIABLES = ("tilt", "temp")
UNITS = ("SG", "P")
# Hydrometer temperature correction: reference temperature; smoothing window (readings) for OG/ABV.
REFERENCE_TEMP_C = 20.0
SMOOTH_WINDOW = 5
# Where the forwarded gravity comes from: the iSpindel's own value or the relay's formula.
MODES = ("device", "formula")
MAX_CALIBRATION_POINTS = 50
# Grainfather treats "gravity" as degrees Plato unless the device name ends with ",SG".
SG_SUFFIX = ",SG"

_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.Pow: operator.pow}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}

Formula = Callable[[float, float | None], float]


def compile_formula(text: str) -> Formula:
    """Parse an iSpindel-style polynomial like ``0.95 + 0.0016*tilt + 1.7e-6*tilt^2``.

    Only numbers, ``tilt``, ``temp``, + - * / ^ (or **) and parentheses are allowed.
    Raises ValueError with a message suitable for the dashboard.
    """
    text = text.strip()
    if not text:
        raise ValueError("Formel ist leer")
    if len(text) > MAX_FORMULA_CHARS:
        raise ValueError(f"Formel ist länger als {MAX_FORMULA_CHARS} Zeichen")
    try:
        # U+2212 (typographic minus) sneaks in when copying formulas from web pages or documents.
        tree = ast.parse(text.replace("^", "**").replace("\u2212", "-"), mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Formel ist ungültig: {exc.msg}") from None

    for node in ast.walk(tree):
        if isinstance(node, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Load, *_BINARY, *_UNARY)):
            continue
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            continue
        if isinstance(node, ast.Name) and node.id in VARIABLES:
            continue
        label = node.id if isinstance(node, ast.Name) else ast.unparse(node) if isinstance(node, ast.expr) else type(node).__name__
        raise ValueError(f"Nicht erlaubt in der Formel: {label!r} (erlaubt: Zahlen, tilt, temp, + - * / ^)")

    def evaluate(node: ast.AST, env: dict[str, float | None]) -> float:
        if isinstance(node, ast.Expression):
            return evaluate(node.body, env)
        if isinstance(node, ast.Constant):
            return float(node.value)   # floats only: huge integer powers would never finish
        if isinstance(node, ast.Name):
            value = env[node.id]
            if value is None:
                raise ValueError(f"{node.id} fehlt im Datensatz")
            return value
        if isinstance(node, ast.UnaryOp):
            return _UNARY[type(node.op)](evaluate(node.operand, env))
        return _BINARY[type(node.op)](evaluate(node.left, env), evaluate(node.right, env))

    def formula(tilt: float, temp: float | None = None) -> float:
        try:
            result = evaluate(tree, {"tilt": tilt, "temp": temp})
        except (ArithmeticError, TypeError) as exc:
            raise ValueError(f"Formel nicht berechenbar: {exc}") from None
        if isinstance(result, complex):
            raise ValueError("Formel liefert keine reelle Zahl")
        return result

    formula(45.0, 20.0)   # surface e.g. division by zero right away
    return formula


def sg_to_plato(sg: float) -> float:
    return -616.868 + 1111.14 * sg - 630.272 * sg ** 2 + 135.997 * sg ** 3


def plato_to_sg(plato: float) -> float:
    return 1 + plato / (258.6 - plato / 258.2 * 227.1)


def _to_fahrenheit(temp: float, units: str | None) -> float:
    units = (units or "C").upper()
    if units == "F":
        return temp
    if units == "K":
        temp -= 273.15
    return temp * 9 / 5 + 32


def _hydrometer_factor(temp_f: float) -> float:
    return (1.00130346 - 0.000134722124 * temp_f + 0.00000204052596 * temp_f ** 2
            - 0.00000000232820948 * temp_f ** 3)


def temp_correct(sg: float, temp: float | None, units: str | None = "C") -> float:
    """SG corrected to REFERENCE_TEMP_C with the standard hydrometer polynomial (T in °F).

    Missing units count as °C; without a temperature the value is returned unchanged."""
    if temp is None:
        return sg
    reference = _to_fahrenheit(REFERENCE_TEMP_C, "C")
    return sg * _hydrometer_factor(_to_fahrenheit(temp, units)) / _hydrometer_factor(reference)


def rolling_median(values: list[float], window: int = SMOOTH_WINDOW) -> list[float]:
    """Trailing median over `window` values; empty if there are fewer values than that."""
    return [median(values[i - window + 1:i + 1]) for i in range(window - 1, len(values))]


# Outlier detection (Hampel filter): a value is an outlier if it is further than HAMPEL_K scaled MADs from the
# median of its centered window, and at least HAMPEL_MIN_SG (so a very flat series doesn't flag sensor noise).
HAMPEL_WINDOW = 7
HAMPEL_K = 3.0
HAMPEL_MIN_SG = 0.0015


def hampel(values: list[float], window: int = HAMPEL_WINDOW, k: float = HAMPEL_K,
           min_threshold: float = HAMPEL_MIN_SG) -> list[tuple[int, float]]:
    """Indexes of outliers with the median of their window (the expected value). Windows shrink at the ends."""
    half = window // 2
    found = []
    for i, x in enumerate(values):
        neighbours = values[max(0, i - half):i + half + 1]
        if len(neighbours) < 3:
            continue
        med = median(neighbours)
        mad = median(abs(v - med) for v in neighbours)
        if abs(x - med) > max(k * 1.4826 * mad, min_threshold):
            found.append((i, med))
    return found


def abv(og: float, sg: float) -> float:
    """Alcohol in % vol from original and current SG (more accurate than 131.25 * ΔSG at high gravity)."""
    return max(0.0, 76.08 * (og - sg) / (1.775 - og) * sg / 0.794)


def fit_polynomial(points: list[tuple[float, float]], degree: int) -> list[float]:
    """Least-squares polynomial through (tilt, sg) points; returns coefficients c0..c<degree>."""
    if not 1 <= degree <= 3:
        raise ValueError("Grad muss 1, 2 oder 3 sein")
    if len({round(t, 6) for t, _ in points}) <= degree:
        raise ValueError(f"Für Grad {degree} werden mindestens {degree + 1} Punkte mit verschiedenen Winkeln gebraucht")
    n = degree + 1
    # Normal equations A c = b with A[i][j] = sum t^(i+j), b[i] = sum sg * t^i; Gauss with partial pivoting.
    a = [[sum(t ** (i + j) for t, _ in points) for j in range(n)] + [sum(g * t ** i for t, g in points)]
         for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            raise ValueError("Punkte reichen für diesen Grad nicht aus")
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(n):
            if r != col:
                f = a[r][col] / a[col][col]
                a[r] = [x - f * y for x, y in zip(a[r], a[col])]
    return [a[i][n] / a[i][i] for i in range(n)]


def format_polynomial(coefficients: list[float]) -> str:
    """Coefficients c0..cn as an iSpindel formula, e.g. ``0.959105+0.00160272*tilt+0.00000172568*tilt^2``.

    8 significant digits, always written out as a decimal (no exponent), which is easier to read and to
    compare with the formula in the iSpindel."""
    terms = []
    for power, c in enumerate(coefficients):
        value = f"{Decimal(f'{c:.8g}'):f}"
        term = value if power == 0 else f"{value}*tilt" if power == 1 else f"{value}*tilt^{power}"
        terms.append(term if not terms or term.startswith("-") else "+" + term)
    return "".join(terms)


@dataclass
class Converted:
    gravity_sg: float | None   # corrected gravity in SG (None if neither formula nor device value)
    body: bytes                # body to forward to Grainfather
    note: str | None           # why the formula could not be applied, if so


class GravityPolicy:
    """Gravity source (iSpindel value or own formula) and Grainfather unit. Persisted in the DB like ForwardPolicy."""

    def __init__(self, db: "Database", formula: str, unit: str) -> None:
        self._db = db
        stored = db.get_settings()
        self.unit = stored.get("grainfather_unit", unit.upper())
        if self.unit not in UNITS:
            log.warning("Unknown GRAINFATHER_UNIT %r, using SG", self.unit)
            self.unit = "SG"
        # Unit the dashboard shows gravity in; independent of what Grainfather gets.
        self.display_unit = stored.get("display_unit", "SG")
        if self.display_unit not in UNITS:
            self.display_unit = "SG"
        # Every gravity the relay stores, shows and sends is corrected to REFERENCE_TEMP_C (default on).
        self.temp_comp = stored.get("temp_compensation", "1") != "0"
        self.formula_text = ""
        self._formula: Formula | None = None
        try:
            self._set_formula(stored.get("gravity_formula", formula))
        except ValueError as exc:
            log.error("Ignoring invalid gravity formula: %s", exc)
        # Without a stored choice, a configured formula means "use it".
        self.mode = stored.get("gravity_mode", "formula" if self._formula else "device")
        if self.mode not in MODES or (self.mode == "formula" and self._formula is None):
            self.mode = "device"
        try:
            self.calibration = json.loads(stored.get("calibration_points", "[]"))
        except json.JSONDecodeError:
            self.calibration = []

    def _set_formula(self, text: str) -> None:
        text = text.strip()
        self._formula = compile_formula(text) if text else None
        self.formula_text = text

    def as_dict(self) -> dict:
        return {"gravity_mode": self.mode, "gravity_formula": self.formula_text, "grainfather_unit": self.unit,
                "display_unit": self.display_unit, "temp_compensation": self.temp_comp}

    def update(self, formula: str | None, unit: str | None, mode: str | None = None,
               display_unit: str | None = None, temp_compensation: bool | None = None) -> None:
        """Raises ValueError for an invalid formula, unit or mode; nothing is changed then."""
        if any(u is not None and u not in UNITS for u in (unit, display_unit)):
            raise ValueError(f"Einheit muss eine von {', '.join(UNITS)} sein")
        if mode is not None and mode not in MODES:
            raise ValueError(f"Modus muss einer von {', '.join(MODES)} sein")
        compiled = self._formula
        if formula is not None:
            compiled = compile_formula(formula) if formula.strip() else None
        if (mode or self.mode) == "formula" and compiled is None:
            raise ValueError("Für „eigene Formel“ bitte eine Formel eingeben")
        if formula is not None:
            self._set_formula(formula)
            self._db.set_setting("gravity_formula", self.formula_text)
        if unit is not None:
            self.unit = unit
            self._db.set_setting("grainfather_unit", unit)
        if mode is not None:
            self.mode = mode
            self._db.set_setting("gravity_mode", mode)
        if display_unit is not None:
            self.display_unit = display_unit
            self._db.set_setting("display_unit", display_unit)
        if temp_compensation is not None:
            self.temp_comp = temp_compensation
            self._db.set_setting("temp_compensation", "1" if temp_compensation else "0")

    def set_calibration(self, points: list[dict]) -> None:
        self.calibration = points
        self._db.set_setting("calibration_points", json.dumps(points))

    def compensate(self, sg: float | None, temperature: float | None, units: str | None) -> float | None:
        """SG @20 °C if the compensation is on (and the reading has a temperature), else unchanged."""
        if sg is None or not self.temp_comp:
            return sg
        return temp_correct(sg, temperature, units)

    def compute(self, fields: dict[str, Any]) -> tuple[float | None, str | None]:
        """Gravity in SG (@20 °C with the compensation on) and, if the formula could not be applied, the reason."""
        value, note = self._raw_gravity(fields)
        return self.compensate(value, fields.get("temperature"), fields.get("temp_units")), note

    def _raw_gravity(self, fields: dict[str, Any]) -> tuple[float | None, str | None]:
        device = fields.get("gravity")
        if self.mode == "device" or self._formula is None:
            return device, None
        if fields.get("angle") is None:
            return device, "Kein Winkel im Datensatz – Gravity der iSpindel verwendet"
        try:
            return self._formula(fields["angle"], fields.get("temperature")), None
        except ValueError as exc:
            return device, f"{exc} – Gravity der iSpindel verwendet"

    def convert(self, payload: Any, body: bytes, fields: dict[str, Any]) -> Converted:
        gravity, note = self.compute(fields)
        if not isinstance(payload, dict) or gravity is None:
            return Converted(gravity, body, note)

        out = dict(payload)
        gravity_key = next((k for k in out if str(k).lower() == "gravity"), "gravity")
        name_key = next((k for k in out if str(k).lower() == "name"), "name")
        name = str(out.get(name_key) or "iSpindel")
        if name.upper().endswith(SG_SUFFIX):
            name = name[:-len(SG_SUFFIX)]
        if self.unit == "SG":
            out[gravity_key] = round(gravity, 4)
            out[name_key] = name + SG_SUFFIX
        else:
            out[gravity_key] = round(sg_to_plato(gravity), 2)
            out[name_key] = name
        return Converted(gravity, json.dumps(out).encode(), note)
