import streamlit as st
from pypdf import PdfReader
from pydantic import BaseModel
from google import genai

MODELS = ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
MAX_CHARS = 30000


class Question(BaseModel):
    question: str
    options: list[str]
    answer_number: int  # 1 to 4
    explanation: str


def read_pdf(pdf):
    text = " ".join(p.extract_text() or "" for p in PdfReader(pdf).pages)
    return text.strip()


def pick_text(text):
    """For long notes, take parts from the start, middle and end."""
    if len(text) <= MAX_CHARS:
        return text
    part = MAX_CHARS // 3
    middle = len(text) // 2 - part // 2
    return "\n...\n".join([text[:part], text[middle:middle + part], text[-part:]])


def make_quiz(notes, count):
    client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
    prompt = (
        f"Make {count} multiple-choice questions using only these notes. "
        "Each question needs exactly 4 different options and one correct answer. "
        "answer_number is 1, 2, 3 or 4. Explain each answer in one sentence.\n\n"
        f"Notes:\n{notes}"
    )
    config = {"response_mime_type": "application/json",
              "response_schema": list[Question]}
    for model in MODELS:
        try:
            reply = client.models.generate_content(
                model=model, contents=prompt, config=config)
            # keep only questions that are complete and valid
            quiz = [q for q in (reply.parsed or [])
                    if len(set(q.options)) == 4 and 1 <= q.answer_number <= 4]
            if quiz:
                return quiz[:count]
        except Exception as e:
            print(model, "failed:", e)
    return []


st.title("Quiz Maker")
st.caption("Upload a text-based PDF. Don't upload private documents.")
pdf = st.file_uploader("Upload your notes", type="pdf")
count = st.slider("Number of questions", 3, 10, 5)

if st.button("Make quiz", disabled=pdf is None):
    try:
        notes = read_pdf(pdf)
    except Exception:
        st.error("Couldn't read this PDF. Please try another one.")
        st.stop()
    if not notes:
        st.error("No text found. Scanned PDFs won't work.")
        st.stop()

    with st.spinner("Writing questions..."):
        quiz = make_quiz(pick_text(notes), count)
    if not quiz:
        st.error("Couldn't make a quiz right now. Please try again later.")
        st.stop()

    st.session_state.quiz = quiz
    # a new number gives the new quiz fresh, empty answer buttons
    st.session_state.quiz_id = st.session_state.get("quiz_id", 0) + 1

if "quiz" in st.session_state:
    quiz = st.session_state.quiz
    with st.form(f"form_{st.session_state.quiz_id}"):
        answers = []
        for n, q in enumerate(quiz):
            st.markdown(f"**Question {n + 1}.** {q.question}")
            answers.append(st.radio(
                f"Answer for question {n + 1}", q.options, index=None,
                key=f"q{st.session_state.quiz_id}_{n}",
                label_visibility="collapsed"))
        submitted = st.form_submit_button("Check answers")

    if submitted:
        score = 0
        for n, (q, chosen) in enumerate(zip(quiz, answers)):
            correct = q.options[q.answer_number - 1]
            if chosen == correct:
                score += 1
                st.success(f"Question {n + 1}: correct. {q.explanation}")
            else:
                st.error(f"Question {n + 1}: the answer is {correct}. {q.explanation}")
        st.subheader(f"Your score: {score} out of {len(quiz)}")
