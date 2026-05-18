from flask import Flask, render_template, request, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, date, timedelta
import calendar
import requests

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///habitflow_pro.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

YANDEX_API_KEY = "fa0f11a5-fd86-48c2-b07f-ef6e45a933a8"

class Habit(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    habit_type = db.Column(db.String(10), default='good')
    points = db.Column(db.Integer, default=50)
    logs = db.relationship('Log', backref='habit', cascade="all, delete-orphan")

class Log(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    habit_id = db.Column(db.Integer, db.ForeignKey('habit.id'), nullable=False)
    log_date = db.Column(db.Date, default=date.today)

class Note(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.Date, default=date.today)

class UserConfig(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    city = db.Column(db.String(100), default="Москва")
    lat = db.Column(db.Float, default=55.75)
    lon = db.Column(db.Float, default=37.62)

with app.app_context():
    db.create_all()
    if not UserConfig.query.first():
        db.session.add(UserConfig())
        db.session.commit()

def get_weather():
    config = UserConfig.query.first()
    try:
        url = f"https://api.weather.yandex.ru/v2/informers?lat={config.lat}&lon={config.lon}"
        headers = {"X-Yandex-API-Key": YANDEX_API_KEY}
        res = requests.get(url, headers=headers, timeout=2)
        data = res.json()
        return {"temp": data['fact']['temp'], "city": config.city}
    except:
        return {"temp": "?", "city": config.city}

def get_badges(total):
    return [
        {"icon": "🌟", "name": "Первые шаги", "desc": "100+ баллов", "unlocked": total >= 100},
        {"icon": "🔥", "name": "На огне", "desc": "500+ баллов", "unlocked": total >= 500},
        {"icon": "💪", "name": "Силач", "desc": "1000+ баллов", "unlocked": total >= 1000},
        {"icon": "🚀", "name": "Легенда", "desc": "5000+ баллов", "unlocked": total >= 5000},
        {"icon": "👑", "name": "Мастер", "desc": "10000+ баллов", "unlocked": total >= 10000},
    ]

def get_streak(habit):
    logs = sorted([l.log_date for l in habit.logs], reverse=True)
    if not logs: return 0
    count, check_date = 0, date.today()
    if logs[0] != check_date: check_date -= timedelta(days=1)
    for log_date in logs:
        if log_date == check_date:
            count += 1
            check_date -= timedelta(days=1)
        elif log_date < check_date: break
    return count

def get_calendar_grid():
    today = date.today()
    _, last_day = calendar.monthrange(today.year, today.month)
    grid = []
    for day in range(1, last_day + 1):
        d = date(today.year, today.month, day)
        count = Log.query.filter_by(log_date=d).count()
        grid.append({'day': day, 'intensity': min(count, 4)})
    return grid

@app.route('/')
def index():
    all_logs = Log.query.all()
    total = sum([l.habit.points if l.habit.habit_type == 'good' else -l.habit.points for l in all_logs])
    today_logs = Log.query.filter_by(log_date=date.today()).all()
    habits_data = []
    for h in Habit.query.all():
        habits_data.append({
            'obj': h, 'streak': get_streak(h),
            'is_done': any(l.habit_id == h.id for l in today_logs)
        })
    labels, values = [], []
    for i in range(6, -1, -1):
        d = date.today() - timedelta(days=i)
        labels.append(d.strftime('%d.%m'))
        d_logs = Log.query.filter_by(log_date=d).all()
        values.append(sum([l.habit.points if l.habit.habit_type == 'good' else -l.habit.points for l in d_logs]))

    return render_template('index.html', habits=habits_data, total=total, 
                           today_pts=sum([l.habit.points if l.habit.habit_type == 'good' else -l.habit.points for l in today_logs]),
                           labels=labels, values=values, calendar_grid=get_calendar_grid(),
                           month_name=calendar.month_name[date.today().month],
                           badges=get_badges(total), weather=get_weather())

@app.route('/set_city', methods=['POST'])
def set_city():
    city_name = request.form.get('city_name')
    try:
        geo_url = f"https://nominatim.openstreetmap.org/search?q={city_name}&format=json&limit=1"
        res = requests.get(geo_url, headers={'User-Agent': 'HabitFlow'}).json()
        if res:
            config = UserConfig.query.first()
            config.city = city_name
            config.lat = float(res[0]['lat'])
            config.lon = float(res[0]['lon'])
            db.session.commit()
    except:
        pass
    return redirect(url_for('index'))

@app.route('/toggle/<int:habit_id>')
def toggle_habit(habit_id):
    log = Log.query.filter_by(habit_id=habit_id, log_date=date.today()).first()
    if log: db.session.delete(log)
    else: db.session.add(Log(habit_id=habit_id))
    db.session.commit()
    return redirect(url_for('index'))

@app.route('/habits_management')
def habits_page():
    all_habits = Habit.query.all()
    return render_template('habits.html', habits=all_habits)

@app.route('/add_habit', methods=['POST'])
def add_habit():
    db.session.add(Habit(name=request.form['name'], habit_type=request.form['type'], points=int(request.form['points'])))
    db.session.commit()
    return redirect(url_for('habits_page'))

@app.route('/delete_habit/<int:habit_id>')
def delete_habit(habit_id):
    h = Habit.query.get(habit_id)
    if h:
        db.session.delete(h)
        db.session.commit()
    return redirect(url_for('habits_page'))

@app.route('/notes_diary', methods=['GET', 'POST'])
def notes_page():
    if request.method == 'POST':
        db.session.add(Note(text=request.form['text']))
        db.session.commit()
        return redirect(url_for('notes_page'))
    all_notes = Note.query.order_by(Note.id.desc()).all()
    return render_template('notes.html', notes=all_notes)

if __name__ == '__main__':
    app.run(debug=True)