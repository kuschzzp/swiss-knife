"""私人姿势文档的有界结构校验；文档仅作为数据存储，不解释任何脚本或外部地址。"""

import json
import re

from fastapi import HTTPException

LEGACY_POSE_MAX_BYTES = 64_000
POSE_DOCUMENT_MAX_BYTES = 256_000

JOINTS = (
    "pelvis",
    "spine",
    "chest",
    "neck",
    "head",
    "leftShoulder",
    "leftElbow",
    "leftWrist",
    "rightShoulder",
    "rightElbow",
    "rightWrist",
    "leftHip",
    "leftKnee",
    "leftAnkle",
    "rightHip",
    "rightKnee",
    "rightAnkle",
)
SCENE_JOINTS = (*JOINTS, "leftToe", "rightToe", "leftClavicle", "rightClavicle")
AXES = ("x", "y", "z")
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
SIDES = ("left", "right")
POINTS = ("leftPalm", "rightPalm", "leftFoot", "rightFoot", "leftForefoot", "rightForefoot", "seat")
BACKGROUNDS = ("paper", "white", "dark")
RATIOS = ("portrait", "square", "landscape")
PROP_KINDS = (
    "chair",
    "table",
    "step",
    "bench",
    "stool",
    "eyes",
    "glasses",
    "sunglasses",
    "umbrella",
    "fan",
    "book",
    "phone",
    "camera",
    "flower",
    "bag",
)
SCENE_KEYS = (
    "version",
    "name",
    "figures",
    "props",
    "contacts",
    "views",
    "camera",
    "ratio",
    "background",
    "grid",
    "renderMode",
)
IDENTIFIER = re.compile(r"[A-Za-z0-9._:-]{1,80}")


def joint_limits(joint: str, axis: str) -> tuple[int, int]:
    """与编辑器关节约束一致，避免保存后无法重新加载的姿势。"""
    if joint.endswith("Knee"):
        return (0, 155) if axis == "x" else (-15, 15)
    if joint.endswith("Elbow"):
        return (-155, 5) if axis == "x" else (-40, 40)
    if joint.endswith("Ankle"):
        return (-45, 65) if axis == "x" else (-35, 35)
    if joint in {"head", "neck"}:
        return (-85, 85) if axis == "y" else (-50, 50)
    if joint in {"spine", "chest"}:
        return (-45, 60) if axis == "x" else (-45, 45)
    if joint == "pelvis":
        return (-60, 60)
    if joint.endswith("Hip"):
        return (-135, 85) if axis == "x" else (-75, 75)
    return (-180, 180)


def _record(value, keys) -> dict:
    if not isinstance(value, dict) or value.keys() != set(keys):
        raise ValueError()
    return value


def _array(value, minimum: int, maximum: int) -> list:
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError()
    return value


def _number(value, minimum: float, maximum: float) -> None:
    if type(value) not in (int, float) or not minimum <= value <= maximum:
        raise ValueError()


def _label(value) -> None:
    if not isinstance(value, str) or len(value) > 120 or "\0" in value:
        raise ValueError()
    value.encode("utf-8")


def _identifier(value) -> str:
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError()
    return value


def _records_by_id(value, minimum: int, maximum: int, keys) -> dict[str, dict]:
    entries = {}
    for raw in _array(value, minimum, maximum):
        entry = _record(raw, keys)
        identifier = _identifier(entry["id"])
        if identifier in entries:
            raise ValueError()
        entries[identifier] = entry
    return entries


def _vector(value, minimum: float = -100, maximum: float = 100) -> None:
    for component in _array(value, 3, 3):
        _number(component, minimum, maximum)


def _rotation(value) -> None:
    for angle in _record(value, AXES).values():
        _number(angle, -180, 180)


def _camera(value, *, position_limit: int, target_limit: int, zoom: tuple[float, float]) -> None:
    camera = _record(value, ("position", "target", "zoom"))
    _vector(camera["position"], -position_limit, position_limit)
    _vector(camera["target"], -target_limit, target_limit)
    _number(camera["zoom"], *zoom)


def _validate_legacy_pose(raw: dict) -> None:
    _record(
        raw,
        (
            "version",
            "presetId",
            "name",
            "rotations",
            "height",
            "yaw",
            "bodyScale",
            "background",
            "skeleton",
            "grid",
            "prop",
            "ratio",
            "camera",
        ),
    )
    _label(raw["presetId"])
    rotations = _record(raw["rotations"], JOINTS)
    for joint, rotation in rotations.items():
        for axis, angle in _record(rotation, AXES).items():
            _number(angle, *joint_limits(joint, axis))
    _number(raw["height"], 0.15, 1.5)
    _number(raw["yaw"], -180, 180)
    _number(raw["bodyScale"], 0.65, 1.25)
    if raw["prop"] not in ("none", "chair") or type(raw["skeleton"]) is not bool:
        raise ValueError()
    _camera(raw["camera"], position_limit=20, target_limit=5, zoom=(0.25, 4))


def _validate_figure(figure: dict) -> None:
    _label(figure["name"])
    _vector(figure["position"])
    _rotation(figure["rotation"])
    _number(figure["scale"], 0.25, 4)
    for proportion in _record(figure["proportions"], ("torso", "arms", "legs")).values():
        _number(proportion, 0.5, 1.75)
    for rotation in _record(figure["rotations"], SCENE_JOINTS).values():
        _rotation(rotation)
    for hand in _record(figure["hands"], SIDES).values():
        for finger in _record(hand, FINGERS).values():
            for joint in _array(finger, 3, 3):
                _rotation(joint)
    if type(figure["visible"]) is not bool or type(figure["locked"]) is not bool:
        raise ValueError()


def _endpoint(value: dict, figures: dict[str, dict]) -> tuple[str, str]:
    figure_id = _identifier(value["figureId"])
    point = value["point"]
    if figure_id not in figures or point not in POINTS:
        raise ValueError()
    return figure_id, point


def _validate_contact(contact: dict, figures: dict[str, dict], props: dict[str, dict]) -> None:
    source = _endpoint(_record(contact["source"], ("figureId", "point")), figures)
    target = contact["target"]
    if not isinstance(target, dict):
        raise ValueError()
    match target.get("kind"):
        case "figure":
            _record(target, ("kind", "figureId", "point"))
            if _endpoint(target, figures) == source:
                raise ValueError()
        case "world":
            _record(target, ("kind", "position", "rotation"))
            _vector(target["position"])
            _rotation(target["rotation"])
        case "prop":
            _record(target, ("kind", "propId", "offset", "rotation"))
            if _identifier(target["propId"]) not in props:
                raise ValueError()
            _vector(target["offset"])
            _rotation(target["rotation"])
        case _:
            raise ValueError()


def _validate_scene_pose(raw: dict) -> None:
    _record(raw, (*SCENE_KEYS, "asset") if "asset" in raw else SCENE_KEYS)
    figures = _records_by_id(
        raw["figures"],
        1,
        16,
        (
            "id",
            "name",
            "position",
            "rotation",
            "scale",
            "proportions",
            "rotations",
            "hands",
            "visible",
            "locked",
        ),
    )
    props = _records_by_id(raw["props"], 0, 32, ("id", "kind", "position", "rotation", "scale"))
    contacts = _records_by_id(raw["contacts"], 0, 64, ("id", "source", "target"))
    views = _records_by_id(raw["views"], 0, 24, ("id", "name", "camera", "ratio"))
    for figure in figures.values():
        _validate_figure(figure)
    for prop in props.values():
        if prop["kind"] not in PROP_KINDS:
            raise ValueError()
        _vector(prop["position"])
        _rotation(prop["rotation"])
        _vector(prop["scale"], 0.1, 10)
    for contact in contacts.values():
        _validate_contact(contact, figures, props)
    for view in views.values():
        _label(view["name"])
        _camera(view["camera"], position_limit=100, target_limit=100, zoom=(0.1, 10))
        if view["ratio"] not in RATIOS:
            raise ValueError()
    _camera(raw["camera"], position_limit=100, target_limit=100, zoom=(0.1, 10))
    if raw["renderMode"] not in ("mannequin", "skeleton", "depth"):
        raise ValueError()
    if "asset" in raw:
        asset = raw["asset"]
        if len(figures) != 1 or props or contacts or not isinstance(asset, dict):
            raise ValueError()
        if asset.get("kind") == "hand":
            _record(asset, ("kind", "side"))
            if asset["side"] not in SIDES:
                raise ValueError()
        elif _record(asset, ("kind",))["kind"] != "figure":
            raise ValueError()


def parse_pose_document(text: str | None, kind: str) -> dict | None:
    """接受旧版单人姿势和新版多人场景，统一拒绝无效数据。"""
    if text is None:
        return None
    try:
        if kind != "pose":
            raise ValueError()
        byte_count = len(text.encode("utf-8"))
        if byte_count > POSE_DOCUMENT_MAX_BYTES:
            raise ValueError()
        raw = json.loads(text)
        if not isinstance(raw, dict) or type(raw.get("version")) is not int:
            raise ValueError()
        if raw["version"] == 1 and byte_count <= LEGACY_POSE_MAX_BYTES:
            _validate_legacy_pose(raw)
        elif raw["version"] == 2:
            _validate_scene_pose(raw)
        else:
            raise ValueError()
        _label(raw["name"])
        if raw["background"] not in BACKGROUNDS or raw["ratio"] not in RATIOS:
            raise ValueError()
        if type(raw["grid"]) is not bool:
            raise ValueError()
        return raw
    except (ValueError, KeyError, TypeError, RecursionError):
        raise HTTPException(422, "姿势文档无效，请重新导出姿势文件。") from None
