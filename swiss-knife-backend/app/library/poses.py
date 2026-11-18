"""私人姿势文档的有界结构校验；文档仅作为数据存储，不解释任何脚本或外部地址。"""

import json
import math

from fastapi import HTTPException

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


def parse_pose_document(text: str | None, kind: str) -> dict | None:
    """只接受v1姿势快照，限制长度、关节和相机数值，错误不回显用户原文。"""
    if text is None:
        return None
    try:
        if kind != "pose" or len(text.encode("utf-8")) > 64_000:
            raise ValueError()
        raw = json.loads(text)
        if not isinstance(raw, dict) or type(raw.get("version")) is not int or raw["version"] != 1:
            raise ValueError()

        def number(value, minimum, maximum):
            if (
                type(value) not in (int, float)
                or not math.isfinite(value)
                or not minimum <= value <= maximum
            ):
                raise ValueError()

        for key, maximum in (("name", 120), ("presetId", 120)):
            if not isinstance(raw.get(key), str) or len(raw[key]) > maximum or "\0" in raw[key]:
                raise ValueError()
        rotations = raw["rotations"]
        if not isinstance(rotations, dict) or set(rotations) != set(JOINTS):
            raise ValueError()
        for joint in JOINTS:
            if not isinstance(rotations[joint], dict) or set(rotations[joint]) != {"x", "y", "z"}:
                raise ValueError()
            for axis, value in rotations[joint].items():
                number(value, *joint_limits(joint, axis))
        for key, minimum, maximum in (
            ("height", 0.15, 1.5),
            ("yaw", -180, 180),
            ("bodyScale", 0.65, 1.25),
        ):
            number(raw[key], minimum, maximum)
        for key, values in (
            ("background", ("paper", "white", "dark")),
            ("prop", ("none", "chair")),
            ("ratio", ("portrait", "square", "landscape")),
        ):
            if raw[key] not in values:
                raise ValueError()
        if type(raw["skeleton"]) is not bool or type(raw["grid"]) is not bool:
            raise ValueError()
        camera = raw["camera"]
        for key, minimum, maximum in (("position", -20, 20), ("target", -5, 5)):
            if not isinstance(camera[key], list) or len(camera[key]) != 3:
                raise ValueError()
            for value in camera[key]:
                number(value, minimum, maximum)
        number(camera["zoom"], 0.25, 4)
        keys = (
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
        )
        if set(raw) != set(keys) or set(camera) != {"position", "target", "zoom"}:
            raise ValueError()
        return raw
    except (ValueError, KeyError, TypeError, RecursionError):
        raise HTTPException(422, "姿势文档无效，请重新导出64KB以内的v1姿势文件。") from None
