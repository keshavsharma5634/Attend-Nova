"""
Simple liveness challenge for face login, with no extra libraries.

The student takes a normal photo first. Then the app asks for one random action
(close your eyes, or turn your head) and takes a second photo. A printed photo or a
picture on a phone cannot follow a random instruction, so it fails the second step.
It uses the 68-point landmarks that dlib already provides.
"""

import random

import numpy as np

CHALLENGES = {
    "blink": "CLOSE your eyes, then take the photo",
    "turn": "TURN your head to one side, then take the photo",
}

OPEN_EYE_MIN = 0.17       # eyes in the first photo must look at least this open (glasses lower the value)
CLOSED_EYE_MAX = 0.16     # an absolute "clearly closed" level
EYE_DROP_RATIO = 0.75     # or the second photo must be this much narrower than the first
FRONTAL_MAX_OFFSET = 0.11
TURNED_MIN_OFFSET = 0.13  # absolute turned level
TURN_EXTRA = 0.08         # or the nose must have moved at least this much from the first photo


def pick_challenge():
    return random.choice(list(CHALLENGES))


def _eye_ratio(points):
    """Eye aspect ratio from the 6 landmarks of one eye."""
    p = np.asarray(points, dtype=float)
    vertical = np.linalg.norm(p[1] - p[5]) + np.linalg.norm(p[2] - p[4])
    horizontal = 2.0 * np.linalg.norm(p[0] - p[3])
    return float(vertical / horizontal) if horizontal else 0.0


def eye_ratio(landmarks):
    """Average eye aspect ratio of a (68, 2) landmark array."""
    lm = np.asarray(landmarks, dtype=float)
    return (_eye_ratio(lm[36:42]) + _eye_ratio(lm[42:48])) / 2.0


def head_offset(landmarks):
    """0 when the nose is centred between the jaw edges; grows as the head turns."""
    lm = np.asarray(landmarks, dtype=float)
    left, right, nose = lm[0][0], lm[16][0], lm[30][0]
    width = right - left
    if width <= 0:
        return 0.0
    return float(abs((nose - left) / width - 0.5))


def challenge_passed(challenge, first_landmarks, second_landmarks):
    """Returns (passed, reason). The reason includes the measured values to help tuning."""
    if challenge == "blink":
        first, second = eye_ratio(first_landmarks), eye_ratio(second_landmarks)
        numbers = f"(eye openness {first:.2f} then {second:.2f})"
        if first < OPEN_EYE_MIN:
            return False, f"Keep your eyes wide open in the FIRST photo and look straight at the camera. {numbers}"
        if second <= CLOSED_EYE_MAX or second <= first * EYE_DROP_RATIO:
            return True, ""
        return False, f"Your eyes did not look closed enough. Close them fully for the second photo. {numbers}"
    if challenge == "turn":
        first, second = head_offset(first_landmarks), head_offset(second_landmarks)
        numbers = f"(head turn {first:.2f} then {second:.2f})"
        if first > FRONTAL_MAX_OFFSET:
            return False, f"Face the camera straight in the FIRST photo. {numbers}"
        if second >= TURNED_MIN_OFFSET or second - first >= TURN_EXTRA:
            return True, ""
        return False, f"Turn your head more to one side for the second photo. {numbers}"
    return False, "Unknown challenge."


def get_landmarks(image_np):
    """(68, 2) landmarks of the single face in the image, or None if there is not exactly one face."""
    from src.pipelines.face_pipeline import load_dlib_models

    detector, shape_predictor, _ = load_dlib_models()
    faces = detector(image_np, 1)
    if len(faces) != 1:
        return None
    shape = shape_predictor(image_np, faces[0])
    return np.array([[shape.part(i).x, shape.part(i).y] for i in range(68)], dtype=float)
