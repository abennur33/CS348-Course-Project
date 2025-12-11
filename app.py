from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text


app = Flask(__name__)
app.secret_key = 'b8e1a2f09d7f4c39868c4f1e6a2c5d3a'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///project.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)


class User(db.Model):
    user_id = db.Column(db.Integer, primary_key=True)
    # username has a unique index; used in login, signup, and /check_username
    username = db.Column(db.String(50), unique=True, index=True, nullable=False)
    password = db.Column(db.String(50), nullable=False)
    salary = db.Column(db.Float, nullable=False)
    state = db.Column(db.String(2), nullable=False)
    monthly_take_home = db.Column(db.Float)


class Bucket(db.Model):
    user_id = db.Column(db.Integer, db.ForeignKey('user.user_id'), primary_key=True)
    name = db.Column(db.String(100), primary_key=True)
    allocation = db.Column(db.Float, nullable=False)
    notes = db.Column(db.String(255))


@app.route('/')
def home():
    if 'user_id' in session:
        return redirect(url_for('profile'))
    return render_template('home.html')


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        salary = float(request.form['salary'])
        state = request.form['state']

        # ORM query is parameterized and benefits from the index on username
        if User.query.filter_by(username=username).first():
            flash("Username already exists.")
            return redirect(url_for('signup'))

        new_user = User(username=username, password=password, salary=salary, state=state)
        new_user.monthly_take_home = salary * 0.75 / 12
        db.session.add(new_user)
        db.session.commit()
        flash("Signup successful. Please log in.")
        return redirect(url_for('login'))
    return render_template('signup.html')


@app.route('/check_username')
def check_username():
    """
    Demo route: checks if a username already exists using a parameterized raw SQL query.
    Used in the demo to show prepared statements and contrast with unsafe string concatenation.
    """
    username = request.args.get('username', '').strip()

    if not username:
        return jsonify({"error": "username parameter is required"}), 400

    # UNSAFE EXAMPLE:
    # unsafe_sql = f"SELECT COUNT(*) AS count FROM user WHERE username = '{username}'"

    # SAFE: parameterized query using a named bind parameter (:username)
    safe_sql = text("SELECT COUNT(*) AS count FROM user WHERE username = :username")
    result = db.session.execute(safe_sql, {"username": username})
    row = result.mappings().first()
    count = row["count"] if row is not None else 0

    return jsonify({"username": username, "exists": count > 0})


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        # ORM query here is parameterized and uses the username index
        user = User.query.filter_by(username=username, password=password).first()
        if user:
            session['user_id'] = user.user_id
            flash("Logged in successfully.")
            return redirect(url_for('profile'))
        flash("Invalid username or password.")
        return redirect(url_for('login'))
    return render_template('login.html')


@app.route('/delete_account', methods=['POST'])
def delete_account():
    """
    Demo route: deletes all buckets for the user and then the user itself
    inside a single explicit transaction to demonstrate atomicity.
    """
    if 'user_id' not in session:
        flash("Please log in first.")
        return redirect(url_for('login'))

    user_id = session['user_id']

    try:
        # Explicit transaction: either all deletes happen, or none do
        with db.session.begin():
            Bucket.query.filter_by(user_id=user_id).delete()
            User.query.filter_by(user_id=user_id).delete()

        session.pop('user_id', None)
        flash("Your account and all associated buckets have been deleted.")
        return redirect(url_for('home'))

    except Exception:
        db.session.rollback()
        flash("Account deletion failed. No data was removed.")
        return redirect(url_for('profile'))


@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_id' not in session:
        flash("Please log in first.")
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])
    if user is None:
        # Stale session (e.g., DB reset or user deleted)
        session.pop('user_id', None)
        flash("Session expired. Please log in again.")
        return redirect(url_for('login'))

    if request.method == 'POST':
        user.salary = float(request.form['salary'])
        user.state = request.form['state']
        user.monthly_take_home = user.salary * 0.75 / 12
        db.session.commit()
        flash("Profile updated.")
    return render_template('profile.html', user=user)


@app.route('/buckets', methods=['GET', 'POST'])
def buckets():
    if 'user_id' not in session:
        flash("Please log in first.")
        return redirect(url_for('login'))

    user_id = session['user_id']
    user = User.query.get(user_id)
    if user is None:
        session.pop('user_id', None)
        flash("Session expired. Please log in again.")
        return redirect(url_for('login'))

    if request.method == 'POST':
        original_name = request.form.get('original_name', None)
        name = request.form['name']
        allocation = float(request.form['allocation'])
        notes = request.form.get('notes', '')

        all_buckets = Bucket.query.filter_by(user_id=user_id).all()
        total_alloc = sum(b.allocation for b in all_buckets if not original_name or b.name != original_name)
        if total_alloc + allocation > user.monthly_take_home:
            flash(f"Allocation exceeds your monthly take-home salary (${user.monthly_take_home:.2f}).")
            buckets_list = Bucket.query.filter_by(user_id=user_id).all()
            return render_template('buckets.html', buckets=buckets_list, edit_bucket_name=original_name, form_data=request.form)

        if original_name:
            bucket = Bucket.query.filter_by(user_id=user_id, name=original_name).first()
            if bucket:
                if name != original_name:
                    db.session.delete(bucket)
                    db.session.flush()
                    new_bucket = Bucket(user_id=user_id, name=name, allocation=allocation, notes=notes)
                    db.session.add(new_bucket)
                else:
                    bucket.allocation = allocation
                    bucket.notes = notes
        else:
            new_bucket = Bucket(user_id=user_id, name=name, allocation=allocation, notes=notes)
            db.session.add(new_bucket)
        db.session.commit()
        flash("Bucket saved.")
        return redirect(url_for('buckets'))

    delete_name = request.args.get('delete')
    if delete_name:
        bucket = Bucket.query.filter_by(user_id=user_id, name=delete_name).first()
        if bucket:
            db.session.delete(bucket)
            db.session.commit()
            flash("Bucket deleted.")
        return redirect(url_for('buckets'))

    edit_name = request.args.get('edit')
    edit_bucket = None
    if edit_name:
        edit_bucket = Bucket.query.filter_by(user_id=user_id, name=edit_name).first()

    buckets_list = Bucket.query.filter_by(user_id=user_id).all()
    return render_template('buckets.html', buckets=buckets_list, edit_bucket=edit_bucket)


@app.route('/report')
def report():
    if 'user_id' not in session:
        flash("Please log in first.")
        return redirect(url_for('login'))

    user_id = session['user_id']
    user = User.query.get(user_id)
    if user is None:
        session.pop('user_id', None)
        flash("Session expired. Please log in again.")
        return redirect(url_for('login'))

    selected_name = request.args.get('bucket_name', '').strip()
    min_alloc = request.args.get('min_alloc', type=float, default=None)
    max_alloc = request.args.get('max_alloc', type=float, default=None)

    query = Bucket.query.filter_by(user_id=user_id)
    if selected_name:
        query = query.filter(Bucket.name == selected_name)
    if min_alloc is not None:
        query = query.filter(Bucket.allocation >= min_alloc)
    if max_alloc is not None:
        query = query.filter(Bucket.allocation <= max_alloc)

    buckets_list = query.all()

    all_names = db.session.query(Bucket.name).filter_by(user_id=user_id).distinct().all()
    all_names = [n[0] for n in all_names]

    total_allocated = sum(b.allocation for b in buckets_list)
    unallocated = user.monthly_take_home - total_allocated

    return render_template(
        'report.html',
        buckets=buckets_list,
        all_names=all_names,
        selected_name=selected_name,
        min_alloc=min_alloc if min_alloc is not None else '',
        max_alloc=max_alloc if max_alloc is not None else '',
        total_allocated=total_allocated,
        unallocated=unallocated,
        monthly_take_home=user.monthly_take_home
    )


@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash("Logged out.")
    return redirect(url_for('home'))


with app.app_context():
    db.create_all()


if __name__ == '__main__':
    app.run(debug=True)
