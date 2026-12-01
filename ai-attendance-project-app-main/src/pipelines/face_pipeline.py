

import dlib
import numpy as np
import face_recognition_models
from sklearn.svm import SVC
import streamlit as st

from src.database.db import get_all_students


@st.cache_resource
def load_dlib_models():
    detector = dlib.get_frontal_face_detector() 


    sp = dlib.shape_predictor(
        face_recognition_models.pose_predictor_model_location()
    )

    facerec = dlib.face_recognition_model_v1(
        face_recognition_models.face_recognition_model_location()
    )

    return detector, sp, facerec

def get_face_embeddings(image_np):
    detector, sp, facerec = load_dlib_models()
    faces = detector(image_np, 1)

    encodings= []

    for face in faces:
        shape = sp(image_np, face)
        face_descriptor = facerec.compute_face_descriptor(image_np, shape, 1) #128 embedding

        encodings.append(np.array(face_descriptor))
    return encodings

#@st.cache_resource
def get_trained_model():
    X = []
    y = []


    student_db = get_all_students()

    if not student_db:
        return None
    
    for student in student_db:
        embedding = student.get('face_embedding')
        if embedding:
            X.append(np.array(embedding))
            y.append(student.get('student_id'))

    if len(X) ==0:
        return 0
    
    clf = SVC(kernel='linear', probability=True, class_weight='balanced')

    try:
        clf.fit(X, y)
    except ValueError:
        pass

    return {'clf': clf, 'X':X, "y":y}


def train_classifier():
    st.cache_resource.clear()
    model_data = get_trained_model()
    return bool(model_data)

# A face counts as a match only if its distance to a stored face is at most
# MATCH_THRESHOLD. dlib's usual limit is 0.6, but that is loose: look-alikes and
# poor lighting can fall inside it. 0.5 is safer for logging in.
MATCH_THRESHOLD = 0.5
# With two or more students, the best match must also beat the runner-up by this
# much, so an unclear face is rejected instead of guessed.
MIN_MARGIN = 0.04
# Prints the distances to the terminal so the threshold can be tuned.
FACE_DEBUG = True


def match_face(encoding, known_ids, known_embeddings):
    """
    Finds the closest stored face by distance (no classifier involved).
    Returns (student_id or None, best_distance).
    """
    if not known_ids:
        return None, None

    distances = np.linalg.norm(np.array(known_embeddings) - np.array(encoding), axis=1)
    order = np.argsort(distances)
    best_index = int(order[0])
    best_distance = float(distances[best_index])

    if FACE_DEBUG:
        ranked = [(known_ids[int(i)], round(float(distances[int(i)]), 3)) for i in order[:3]]
        print(f"[face] closest students (id, distance): {ranked}  limit={MATCH_THRESHOLD}")

    if best_distance > MATCH_THRESHOLD:
        return None, best_distance

    if len(order) >= 2:
        runner_up = float(distances[int(order[1])])
        if runner_up - best_distance < MIN_MARGIN:
            return None, best_distance

    return known_ids[best_index], best_distance


def predict_attendance(class_image_np):
    """
    Returns (detected, all_student_ids, number_of_faces_found).
    detected is {student_id: True} for every face that matched a stored student.
    """
    encodings = get_face_embeddings(class_image_np)
    detected_student = {}

    student_db = get_all_students() or []
    known_ids, known_embeddings = [], []
    for student in student_db:
        embedding = student.get("face_embedding")
        if embedding:
            known_ids.append(student.get("student_id"))
            known_embeddings.append(np.array(embedding))

    if not known_ids:
        return detected_student, [], len(encodings)

    for encoding in encodings:
        student_id, _ = match_face(encoding, known_ids, known_embeddings)
        if student_id is not None:
            detected_student[int(student_id)] = True

    return detected_student, sorted(set(known_ids)), len(encodings)
