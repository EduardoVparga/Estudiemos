import streamlit as st
from pymongo import MongoClient
import google.generativeai as genai
import random
from bson.objectid import ObjectId

try:
    genai.configure(api_key=st.secrets["GOOGLE_API_KEY"])
    model = genai.GenerativeModel(st.secrets["GOOGLE_MODEL"])
except Exception as e:
    st.error(f"Error al configurar la IA de Google: {e}")
    st.stop()

try:
    cliente = MongoClient(st.secrets["MONGO_URL"])
    db = cliente[st.secrets["MONGO_DATABASE"]]
    coleccion = db[st.secrets["MONGO_COLECCION"]]
except Exception as e:
    st.error(f"Error al conectar con MongoDB: {e}")
    st.stop()

def get_question(coleccion):
    """Obtiene un documento de pregunta aleatorio de la colección."""
    try:
        return list(coleccion.aggregate([{'$sample': {'size': 1}}]))
    except Exception as e:
        st.error(f"Error al obtener la pregunta de MongoDB: {e}")
        return None

def get_explanation(question_doc):
    """Obtiene una explicación generada por la IA para la pregunta."""
    if not question_doc:
        return "No hay datos de pregunta para generar una explicación."

    prompt = f"""
        {st.secrets.get("TEMPLATE")}

        **PREGUNTA_STEM:**
        {question_doc.get('pregunta', 'No disponible')}

        **OPCIONES:**
        {str(question_doc.get('opciones', 'No disponibles'))}
    """
    try:
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        st.error(f"Error al generar la respuesta de la IA: {e}")
        return "Error al generar la explicación. Por favor, inténtelo de nuevo."

def update_answer_in_db(question_id, new_answers):
    """Actualiza la lista de respuestas de una pregunta en MongoDB."""
    if not new_answers:
        st.warning("No seleccionaste ninguna respuesta para confirmar.")
        return False
    try:
        result = coleccion.update_one(
            {'_id': ObjectId(question_id)},
            {'$set': {'respuesta': new_answers}}
        )
        if result.modified_count > 0:
            return True
        else:
            st.warning("No se pudo encontrar la pregunta para actualizar o la respuesta ya era la misma.")
            return False
    except Exception as e:
        st.error(f"Error al actualizar la base de datos: {e}")
        return False

def load_new_question():
    """Carga una nueva pregunta y reinicia todos los estados de la sesión."""
    question_data = get_question(coleccion)
    if question_data:
        st.session_state.current_question_doc = question_data[0]
        if 'opciones' in st.session_state.current_question_doc:
            random.shuffle(st.session_state.current_question_doc['opciones'])
    else:
        st.session_state.current_question_doc = None
    
    st.session_state.user_answer = []
    st.session_state.answered = False
    st.session_state.explanation = None
    st.session_state.explanation_shown = False
    st.session_state.confirmation_successful = False


st.title("Estudiemos")

if 'current_question_doc' not in st.session_state:
    load_new_question()

q_doc = st.session_state.get('current_question_doc')

if q_doc:
    st.header(q_doc.get('pregunta', 'Pregunta no disponible'))
    options = q_doc.get('opciones', [])
    correct_answers = q_doc.get('respuesta', [])

    if correct_answers:
        st.write("**Elige todas las respuestas que consideres correctas:**")
        user_choices = []
        for option in options:
            if st.checkbox(option, key=f"cb_{option}_{q_doc['_id']}", disabled=st.session_state.get('answered', False)):
                user_choices.append(option)
        
        at_least_one_checked = len(user_choices) > 0

        col1, col2 = st.columns([1, 1])
        with col1:
            if st.button("Verificar Respuesta", disabled=not at_least_one_checked, type="primary"):
                st.session_state.answered = True
                st.session_state.user_answer = user_choices
                st.rerun()
        with col2:
            st.button("Siguiente Pregunta", on_click=load_new_question)

        if st.session_state.get('answered'):
            if set(st.session_state.user_answer) == set(correct_answers):
                st.success(f"¡Correcto! 🎉 Las respuestas son: **{', '.join(correct_answers)}**.")
            else:
                st.error(f"Incorrecto. 😔 Las respuestas correctas eran: **{', '.join(correct_answers)}**.")
            st.divider()
            if not st.session_state.get('explanation'):
                if st.button("🤖 Ver Explicación con IA"):
                    with st.spinner("Generando explicación..."):
                        explanation_text = get_explanation(q_doc)
                        st.session_state.explanation = explanation_text
                    st.rerun()

    else:
        st.info("Esta pregunta es abierta. Elige la respuesta que creas correcta y pide una explicación para confirmar.", icon="✍️")
        
        user_choices = []
        is_disabled = st.session_state.get('confirmation_successful', False)
        
        for option in options:
            if st.checkbox(option, key=f"cb_{option}_{q_doc['_id']}", disabled=is_disabled):
                user_choices.append(option)
        
        st.divider()
        col1, col2 = st.columns([1, 1])

        with col1:
            if not st.session_state.get('explanation_shown'):
                if st.button("🤖 Ver Explicación con IA", type="primary"):
                    st.session_state.explanation_shown = True
                    with st.spinner("La IA está analizando y generando una explicación..."):
                        explanation_text = get_explanation(q_doc)
                        st.session_state.explanation = explanation_text
                    st.rerun()
            else:
                if st.button("Confirmar Respuesta", type="primary", disabled=is_disabled):
                    if update_answer_in_db(q_doc['_id'], user_choices):
                        st.session_state.confirmation_successful = True
                        st.rerun()

        with col2:
            st.button("Siguiente Pregunta", on_click=load_new_question)

        if st.session_state.get('confirmation_successful'):
            st.success("¡Respuesta actualizada! Gracias por contribuir. ✅")

    if st.session_state.get('explanation'):
        st.subheader("Explicación de la IA:")
        st.markdown(st.session_state.explanation)

else:
    st.error("No se pudo cargar ninguna pregunta. Revisa la conexión con la base de datos.")