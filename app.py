from flask import Flask, request, jsonify, session, render_template
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from dotenv import load_dotenv
from datetime import datetime
import os

# Gemini
from google import genai

load_dotenv()

app = Flask(__name__)

app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "mindbloom-secret")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///mindbloom.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

# =======================
# DATABASE MODELS
# =======================

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(120), unique=True)
    password = db.Column(db.String(255))

class Mood(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)
    mood = db.Column(db.String(50))
    note = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Gratitude(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)
    item1 = db.Column(db.Text)
    item2 = db.Column(db.Text)
    item3 = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ChatHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)
    message = db.Column(db.Text)
    response = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Contact(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer)
    name = db.Column(db.String(100))
    relation = db.Column(db.String(100))
    phone = db.Column(db.String(30))

# =======================
# HOME
# =======================

@app.route("/")
def home():
    return render_template("index.html")

# =======================
# REGISTER
# =======================

@app.route("/register", methods=["POST"])
def register():

    data = request.json

    if User.query.filter_by(email=data["email"]).first():
        return jsonify({
            "success": False,
            "message": "Email already exists"
        })

    hashed = bcrypt.generate_password_hash(
        data["password"]
    ).decode("utf-8")

    user = User(
        name=data["name"],
        email=data["email"],
        password=hashed
    )

    db.session.add(user)
    db.session.commit()

    return jsonify({"success": True})

# =======================
# LOGIN
# =======================

@app.route("/login", methods=["POST"])
def login():

    data = request.json

    user = User.query.filter_by(
        email=data["email"]
    ).first()

    if not user:
        return jsonify({
            "success": False,
            "message": "User not found"
        })

    if bcrypt.check_password_hash(
        user.password,
        data["password"]
    ):
        session["user_id"] = user.id

        return jsonify({
            "success": True,
            "name": user.name
        })

    return jsonify({
        "success": False,
        "message": "Wrong password"
    })

# =======================
# LOGOUT
# =======================

@app.route("/logout")
def logout():
    session.clear()
    return jsonify({"success": True})

# =======================
# MOODS
# =======================

@app.route("/save_mood", methods=["POST"])
def save_mood():

    if "user_id" not in session:
        return jsonify({"success": False})

    data = request.json

    mood = Mood(
        user_id=session["user_id"],
        mood=data["mood"],
        note=data.get("note", "")
    )

    db.session.add(mood)
    db.session.commit()

    return jsonify({"success": True})

@app.route("/get_moods")
def get_moods():

    if "user_id" not in session:
        return jsonify([])

    moods = Mood.query.filter_by(
        user_id=session["user_id"]
    ).order_by(Mood.created_at.desc()).all()

    return jsonify([
        {
            "mood": m.mood,
            "note": m.note,
            "date": m.created_at.strftime("%d-%m-%Y %H:%M")
        }
        for m in moods
    ])

# =======================
# GRATITUDE
# =======================

@app.route("/save_gratitude", methods=["POST"])
def save_gratitude():

    if "user_id" not in session:
        return jsonify({"success": False})

    data = request.json

    g = Gratitude(
        user_id=session["user_id"],
        item1=data.get("item1", ""),
        item2=data.get("item2", ""),
        item3=data.get("item3", "")
    )

    db.session.add(g)
    db.session.commit()

    return jsonify({"success": True})

# =======================
# CONTACTS
# =======================

@app.route("/add_contact", methods=["POST"])
def add_contact():

    data = request.json

    c = Contact(
        user_id=session["user_id"],
        name=data["name"],
        relation=data["relation"],
        phone=data["phone"]
    )

    db.session.add(c)
    db.session.commit()

    return jsonify({"success": True})

@app.route("/contacts")
def contacts():

    rows = Contact.query.filter_by(
        user_id=session["user_id"]
    ).all()

    return jsonify([
        {
            "id": c.id,
            "name": c.name,
            "relation": c.relation,
            "phone": c.phone
        }
        for c in rows
    ])

@app.route("/delete_contact/<int:id>", methods=["DELETE"])
def delete_contact(id):

    c = Contact.query.get(id)

    if c:
        db.session.delete(c)
        db.session.commit()

    return jsonify({"success": True})

# =======================
# CHATBOT
# =======================

@app.route("/chat", methods=["POST"])
def chat():

    if "user_id" not in session:
        return jsonify({
            "reply": "Please login first."
        })

    user_message = request.json["message"]

    prompt = f"""
You are Bloom, a supportive mental wellness chatbot.

User:
{user_message}
"""

    try:

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )

        reply = response.text

        db.session.add(
            ChatHistory(
                user_id=session["user_id"],
                message=user_message,
                response=reply
            )
        )

        db.session.commit()

        return jsonify({
            "reply": reply
        })

    except Exception as e:

        return jsonify({
            "reply": str(e)
        })

# =======================
# CHAT HISTORY
# =======================

@app.route("/chat_history")
def chat_history():

    rows = ChatHistory.query.filter_by(
        user_id=session["user_id"]
    ).all()

    return jsonify([
        {
            "message": r.message,
            "response": r.response
        }
        for r in rows
    ])

@app.route("/clear_chat", methods=["POST"])
def clear_chat():

    ChatHistory.query.filter_by(
        user_id=session["user_id"]
    ).delete()

    db.session.commit()

    return jsonify({"success": True})

# =======================
# ANALYTICS
# =======================

@app.route("/analytics")
def analytics():

    moods = Mood.query.filter_by(
        user_id=session["user_id"]
    ).all()

    counts = {}

    for mood in moods:
        counts[mood.mood] = counts.get(
            mood.mood,
            0
        ) + 1

    return jsonify(counts)

# =======================

if __name__ == "__main__":

    with app.app_context():
        db.create_all()

    app.run(debug=True)