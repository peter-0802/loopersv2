from flask import render_template, request, redirect, url_for, flash, session, jsonify
from app import app
import sqlite3
from datetime import datetime
import os
from werkzeug.utils import secure_filename

# Configure upload folder (absolute path)
app.config['UPLOAD_FOLDER'] = os.path.join(app.root_path, 'static', 'event_images')
# Make sure the folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
app.config['RUNNER_UPLOAD_FOLDER'] = os.path.join(app.root_path, 'static', 'runners_image')
os.makedirs(app.config['RUNNER_UPLOAD_FOLDER'], exist_ok=True)
# Allowed extensions
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# Route to display the ranking table

# Route to sign in
@app.route('/signin', methods=['GET', 'POST'])
def signin():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        #user = check_login(email, password)

        conn = sqlite3.connect('loopers.db')
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE username = ? AND password = ?", (email, password))
        user = c.fetchone()
        conn.close()
        
        if user:
            session['usersession'] = {'username': user[1]}
            flash("Logged in successfully.", "success")
            return redirect(url_for('home'))
        else:
            flash("Hmm.. Something went wrong", "danger")
            return redirect(url_for('signin'))

    return render_template('sign_in.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for('signin'))


@app.route('/about', methods=['GET', 'POST'])
def about():
    return render_template('about.html')

@app.route('/event/<int:event_id>')
def event_page(event_id):
    conn = sqlite3.connect('loopers.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT event.*, runners.id AS runner_id, runners.bib_number AS bib_number, runners.name AS runner_name
        FROM event
        LEFT JOIN runners ON runners.race_id = event.id
        WHERE event.id = ?
        order by runner_id desc
    """, (event_id,))
    rows = cursor.fetchall()

    if not rows:
        conn.close()
        return "Event not found", 404

    event = dict(rows[0])

    if 'date' in event and ' to ' in event['date']:
        event['start_date'], event['end_date'] = event['date'].split(' to ')
    else:
        event['start_date'] = event['end_date'] = event['date']

    # Build runners list
    runners = []
    for row in rows:
        if row['runner_id'] is not None:
            runners.append({'id': row['runner_id'], 'name': row['runner_name'], 'bib_number': row['bib_number']})

    # Categories
    cursor.execute("SELECT category FROM event_cat WHERE event_id = ?", (event_id,))
    categories = [row['category'] for row in cursor.fetchall()]
    event['categories'] = categories
    event['categories_str'] = ', '.join(categories)

    # 👉 Auto-discover sponsor images under app/static/sponsors
    # Use app.static_folder for a reliable absolute path
    sponsors_dir = os.path.join(app.static_folder, 'sponsors')
    sponsors = []
    if os.path.isdir(sponsors_dir):
        for f in os.listdir(sponsors_dir):
            if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp')):
                sponsors.append(f)  # pass basenames only

    # Attach to event (your template uses event.get('sponsors', []))
    event['sponsors'] = sponsors

    conn.close()
    return render_template('event_page.html', event=event, runners=runners)


    
@app.route('/', methods=['GET', 'POST'])
def home():    
    #Get
    conn = sqlite3.connect('loopers.db')
    cursor = conn.cursor()
    cursor.execute("SELECT * from event order by id desc;")
    results = cursor.fetchall()
    # For each event, get categories
    event_list = []
    for event in results:
        event_id = event[0]
        cursor.execute('SELECT category FROM event_cat WHERE event_id = ?', (event_id,))
        categories = [row[0] for row in cursor.fetchall()]
        event_list.append({
            'id': event[0],
            'title': event[1],
            'location': event[2],
            'date': event[3],
            'image': event[4],
            'categories': categories
        })
    conn.close()
    events = [row for row in results]
    username = session.get('usersession', {}).get('username')
    return render_template('events.html', event=event_list, username = username) 


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/create_event', methods=['GET', 'POST'])
def create_event():
    if request.method == 'POST':
        event_title = request.form.get('event_title')
        location = request.form.get('event_loc')
        date = request.form.get('date_from') + ' to ' + request.form.get('date_to')
        categories_raw = request.form.get('categories')
        categories = [cat.strip() for cat in categories_raw.split(',') if cat.strip()]

        file = request.files.get('event_image')
        image_filename = None

        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(save_path)
            print(f"[DEBUG] Saved file to: {save_path}")
            image_filename = filename  # Save only filename to DB
        else:
            flash('Invalid image file!', 'danger')
            return redirect(url_for('create_event'))

        try:
            with sqlite3.connect('loopers.db') as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO event (title, location, date, image)
                    VALUES (?, ?, ?, ?)
                """, (event_title, location, date, image_filename))
                event_id = cursor.lastrowid
                for category in categories:
                    cursor.execute("""
                        INSERT INTO event_cat (event_id, category)
                        VALUES (?, ?)
                    """, (event_id, category))
            flash('New Event Added!', 'success')
            return redirect(url_for('home'))
        except Exception as e:
            flash(f'Error: {e}', 'danger')
            return redirect(url_for('home'))
        
    return redirect(url_for('home'))
        
from werkzeug.utils import secure_filename
import os, sqlite3
from flask import request, flash, redirect, url_for

@app.route('/add-runner', methods=['POST'])
def add_runner():
    # Read & normalize inputs
    bib_number = (request.form.get('bib_number') or '').strip()
    runner_name = request.form['runner_name'].strip()
    runner_age = int(request.form['runner_age'])
    runner_sex = request.form['runner_sex']
    event_id = int(request.form['event_id'])
    runner_category = request.form['runner_category']
    runner_photo = request.files.get('runner_photo')

    # Save photo (optional guard if no file was sent)
    photo_filename = None
    if runner_photo and runner_photo.filename:
        file_ext = os.path.splitext(runner_photo.filename)[1]
        safe_name = secure_filename(f"{runner_name}_{event_id}{file_ext}")
        save_path = os.path.join(app.config['RUNNER_UPLOAD_FOLDER'], safe_name)
        os.makedirs(app.config['RUNNER_UPLOAD_FOLDER'], exist_ok=True)
        runner_photo.save(save_path)
        photo_filename = safe_name

    try:
        conn = sqlite3.connect('loopers.db')
        cursor = conn.cursor()

        # 1) Insert with provided bib if present, else as NULL (None)
        cursor.execute("""
            INSERT INTO runners (bib_number, name, age, sex, race_id, race_category, photo)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (bib_number if bib_number else None,
              runner_name, runner_age, runner_sex, event_id, runner_category, photo_filename))

        runner_id = cursor.lastrowid

        # 2) If bib was empty, auto-assign now based on category + id
        if not bib_number:
            auto_bib = f"{runner_category} {runner_id}"
            cursor.execute("UPDATE runners SET bib_number = ? WHERE id = ?", (auto_bib, runner_id))

        conn.commit()
        conn.close()

        flash('Runner registered successfully!', 'success')
        return redirect(url_for('home'))

    except sqlite3.IntegrityError as e:
        # This fires if you add a UNIQUE constraint to bib_number (recommended)
        flash('Bib number already exists!', 'danger')
        return redirect(url_for('home'))

    except Exception as e:
        flash(f'Error: {e}', 'danger')
        return redirect(url_for('home'))



@app.route('/delete_event/<int:event_id>', methods=['GET', 'POST'])
def delete_event(event_id):
    if request.method == 'POST':
        try:
            conn = sqlite3.connect('loopers.db')
            cursor = conn.cursor()
            cursor.execute("""
                delete from event where id = ? 
            """, (event_id,))
            conn.commit()
            conn.close()
            flash('Event Deleted', 'danger')
            return redirect(url_for('home'))  
        except sqlite3.IntegrityError:
            flash('Hmmm...something went wrong', 'danger')
            return redirect(request.url)
        except Exception as e:
            flash(f'Error: {e}', 'danger')
            return redirect(request.url)
    return redirect(url_for('home'))


@app.route('/update_event/<int:event_id>', methods=['POST'])
def update_event(event_id):
    event_title = request.form.get('event_title')
    location = request.form.get('event_loc')
    date = request.form.get('date_from') + ' to ' + request.form.get('date_to')
    categories_raw = request.form.get('categories')
    categories = [cat.strip() for cat in categories_raw.split(',') if cat.strip()]

    file = request.files.get('event_image')
    new_image_filename = None

    try:
        with sqlite3.connect('loopers.db') as conn:
            cursor = conn.cursor()

            # Get old image filename in case no new image is uploaded
            cursor.execute("SELECT image FROM event WHERE id = ?", (event_id,))
            old_image = cursor.fetchone()
            old_image_filename = old_image[0] if old_image else None

            if file and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(save_path)
                new_image_filename = filename
            else:
                new_image_filename = old_image_filename  # fallback to old image

            # Update event info
            cursor.execute("""
                UPDATE event
                SET title = ?, location = ?, date = ?, image = ?
                WHERE id = ?
            """, (event_title, location, date, new_image_filename, event_id))

            # Refresh categories
            cursor.execute("DELETE FROM event_cat WHERE event_id = ?", (event_id,))
            for category in categories:
                cursor.execute("""
                    INSERT INTO event_cat (event_id, category)
                    VALUES (?, ?)
                """, (event_id, category))

        flash('Event updated successfully!', 'success')
        return redirect(url_for('event_page', event_id=event_id))

    except Exception as e:
        flash(f'Error updating event: {e}', 'danger')
        return redirect(request.url)


@app.route('/event_result/<int:event_id>', methods=['GET', 'POST'])
def event_result(event_id):

    now = datetime.now().strftime("%I:%M:%S %p")


    conn = sqlite3.connect('loopers.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # ✅ Get event name
    cursor.execute("SELECT * FROM event WHERE id = ?", (event_id,))
    result = cursor.fetchone()
    if not result:
        flash("Event not found", "danger")
        conn.close()
        return redirect(url_for("home"))

    event_name = result["title"]

    # ✅ Handle recording time
    if request.method == 'POST':
        bib_number = request.form.get('bib_number')
        if not bib_number:
            flash("Please enter a bib number.", "warning")
            return redirect(url_for('event_result', event_id=event_id))

        # ✅ Get runner by bib number
        cursor.execute("SELECT id, bib_number, name FROM runners WHERE bib_number = ?", (bib_number,))
        runner = cursor.fetchone()
        if not runner:
            flash("Bib number not found in registered runners.", "warning")
            conn.close()
            return redirect(url_for('event_result', event_id=event_id))

        r_id, r_bib, r_name = runner
        timestamp = datetime.now().isoformat()

        try:
            cursor.execute("""
                INSERT INTO results (event_id, runner_id, timestamp)
                VALUES (?, ?, ?)
            """, (event_id, r_id, timestamp))
            conn.commit()
            flash(f"Time recorded for {r_name} (Bib {r_bib}).", "success")
        except Exception as e:
            flash(f"Failed to record time: {e}", "danger")

        conn.close()
        return redirect(url_for('event_result', event_id=event_id))

    # ✅ Get selected category from query params
    selected_category = request.args.get("category", "all")

    # ✅ Get all available categories for dropdown
    cursor.execute("SELECT DISTINCT race_category FROM runners WHERE race_category IS NOT NULL")
    categories = cursor.fetchall()

    # ✅ Ranking query
    query = """
    SELECT 
        res.id,
        r.id AS runner_id,
        r.bib_number,
        r.photo,
        r.name,
        r.race_category,
        COUNT(res.id) AS laps_completed,
        strftime('%Y-%m-%d : %I:%M:%S %p', MAX(res.timestamp)) AS last_lap_time,
        ROW_NUMBER() OVER (
            PARTITION BY r.race_category
            ORDER BY COUNT(res.id) DESC,
                     strftime('%s', MAX(res.timestamp)) ASC
        ) AS rank
    FROM results res
    JOIN runners r ON r.id = res.runner_id
    WHERE res.event_id = ?
    {filter_clause}
    GROUP BY r.id, r.race_category
    """

    filter_clause = ""
    params = [event_id]

    if selected_category != "all":
        filter_clause = "AND r.race_category = ?"
        params.append(selected_category)

    cursor.execute(query.format(filter_clause=filter_clause), params)
    ranked_results = cursor.fetchall()

    conn.close()

    return render_template(
        'result.html',
        event_name=event_name,
        v_event_id=event_id,
        results=ranked_results,
        categories=categories,
        selected_category=selected_category,
        cDateTime=now
    )

# Delete a lap
@app.route('/delete_lap/<int:event_id>/<int:runner_id>/<int:result_id>', methods=['POST'])
def delete_lap(event_id, runner_id, result_id):
    conn = sqlite3.connect('loopers.db')
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Delete the lap
    cur.execute("DELETE FROM results WHERE id = ?", (result_id,))
    conn.commit()
    conn.close()

    flash("Lap deleted successfully.", "success")
    return redirect(url_for('edit_result', event_id=event_id, runner_id=runner_id))



# Edit page header + laps
@app.route('/edit_result/<int:event_id>/<int:runner_id>', methods=['GET'])
def edit_result(event_id, runner_id):
    conn = sqlite3.connect('loopers.db')
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Get the event
    cur.execute("SELECT id, title FROM event WHERE id = ?", (event_id,))
    event = cur.fetchone()
    if not event:
        conn.close()
        flash("Event not found.", "danger")
        return redirect(url_for("home"))

    # Get the runner (ensure belongs to this event)
    cur.execute("""
        SELECT id, name, bib_number, race_category, race_id
        FROM runners
        WHERE id = ? AND race_id = ?
    """, (runner_id, event_id))
    runner = cur.fetchone()
    if not runner:
        conn.close()
        flash("Runner not found for this event.", "danger")
        return redirect(url_for("event_result", event_id=event_id))

    # Get all laps (results) for this runner in this event
    cur.execute("""
        SELECT id, timestamp
        FROM results
        WHERE event_id = ? AND runner_id = ?
        ORDER BY timestamp ASC
    """, (event_id, runner_id))
    laps = cur.fetchall()
    conn.close()
    return render_template("edit_result.html", event=event, runner=runner, laps=laps)

# Edit a specific lap timestamp
@app.route('/edit_lap/<int:event_id>/<int:runner_id>/<int:result_id>', methods=['POST'])
def edit_lap(event_id, runner_id, result_id):
    new_timestamp = request.form.get('timestamp')

    conn = sqlite3.connect('loopers.db')
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("UPDATE results SET timestamp = ? WHERE id = ?", (new_timestamp, result_id))
    conn.commit()
    conn.close()

    flash("Lap timestamp updated successfully.", "success")
    return redirect(url_for('edit_result', event_id=event_id, runner_id=runner_id))




# Mobile-friendly scanner
@app.route('/event_scanner/<int:event_id>', methods=['GET', 'POST'])
def event_scanner(event_id):
    conn = sqlite3.connect('loopers.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Get event info
    cursor.execute("SELECT * FROM event WHERE id = ?", (event_id,))
    event = cursor.fetchone()
    if not event:
        conn.close()
        flash("Event not found", "danger")
        return redirect(url_for("home"))

    event_name = event["title"]

    if request.method == 'POST':
        bib_number = request.form.get("bib_number")
        if not bib_number:
            flash("⚠️ Please enter a bib number.", "warning")
            conn.close()
            # ✅ Stay on scanner
            return redirect(url_for('event_scanner', event_id=event_id))

        # Lookup runner
        cursor.execute("SELECT id, bib_number, name FROM runners WHERE bib_number = ?", (bib_number,))
        runner = cursor.fetchone()
        if not runner:
            flash("❌ Bib number not found.", "danger")
            conn.close()
            # ✅ Stay on scanner
            return redirect(url_for('event_scanner', event_id=event_id))

        r_id, r_bib, r_name = runner
        timestamp = datetime.now().isoformat()

        try:
            cursor.execute("""
                INSERT INTO results (event_id, runner_id, timestamp)
                VALUES (?, ?, ?)
            """, (event_id, r_id, timestamp))
            conn.commit()
            flash(f"✅ Lap recorded for {r_name} (Bib {r_bib}).", "success")
        except Exception as e:
            flash(f"Error recording lap: {e}", "danger")
        finally:
            conn.close()

        # ✅ PRG pattern but remain on scanner
        return redirect(url_for('event_scanner', event_id=event_id))

    conn.close()
    return render_template("scanner.html", event_name=event_name, v_event_id=event_id)


@app.route('/quick_log/<int:event_id>', methods=['GET', 'POST'])
def quick_log(event_id):
    conn = sqlite3.connect('loopers.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Get event
    cursor.execute("SELECT * FROM event WHERE id = ?", (event_id,))
    event = cursor.fetchone()
    if not event:
        conn.close()
        if request.method == 'POST' and request.is_json:
            return jsonify({"success": False, "message": "Event not found"}), 404
        flash("Event not found", "danger")
        return redirect(url_for("home"))

    # Get runners
    cursor.execute("SELECT id, name, bib_number FROM runners WHERE race_id = ? ORDER BY bib_number ASC", (event_id,))
    runners = cursor.fetchall()

    if request.method == 'POST':
        runner_id = request.form.get("runner_id")
        if runner_id:
            timestamp = datetime.now().isoformat()
            cursor.execute(
                "INSERT INTO results (event_id, runner_id, timestamp) VALUES (?, ?, ?)",
                (event_id, runner_id, timestamp)
            )
            conn.commit()
            conn.close()

            # ✅ Return JSON for JS (no redirect)
            if request.headers.get("X-Requested-With") == "fetch":
                return jsonify({"success": True, "message": "Lap logged successfully!"})
            
            flash("Lap logged successfully!", "success")
            return redirect(url_for("quick_log", event_id=event_id))

    conn.close()
    return render_template("logger.html", event=event, runners=runners)

@app.route('/update_runner/<int:runner_id>', methods=['POST'])
def update_runner(runner_id):
    # read form
    bib     = request.form.get('bib_number')
    name     = request.form.get('runner_name')
    age      = request.form.get('runner_age') or None
    sex      = request.form.get('runner_sex')
    category = request.form.get('runner_category') or None
    event_id = request.form.get('event_id')  # to redirect back
    file     = request.files.get('runner_photo')

    # save optional photo if provided
    photo_filename = None
    if file and file.filename:
        ext = os.path.splitext(file.filename)[1]
        safe_name = secure_filename(f"{name}_{runner_id}{ext}")
        save_path = os.path.join(app.config['RUNNER_UPLOAD_FOLDER'], safe_name)
        file.save(save_path)
        photo_filename = safe_name

    # update DB
    conn = sqlite3.connect('loopers.db')
    cur = conn.cursor()

    if photo_filename:
        cur.execute("""
            UPDATE runners
               SET bib_number = ?, name = ?, age = ?, sex = ?, race_category = ?, photo = ?
             WHERE id = ?
        """, (bib, name, age, sex, category, photo_filename, runner_id))
    else:
        cur.execute("""
            UPDATE runners
               SET bib_number = ?, name = ?, age = ?, sex = ?, race_category = ?
             WHERE id = ?
        """, (bib, name, age, sex, category, runner_id))

    conn.commit()
    conn.close()
    flash("Runner updated successfully.", "success")
    return redirect(url_for('event_page', event_id=event_id))


@app.route('/delete_runner/<int:runner_id>', methods=['POST'])
def delete_runner(runner_id):
    event_id = request.form.get('event_id')  # redirect back to event page

    conn = sqlite3.connect('loopers.db')
    cur = conn.cursor()

    # Delete the runner
    cur.execute("DELETE FROM runners WHERE id = ?", (runner_id,))

    conn.commit()
    conn.close()

    flash("Runner deleted successfully.", "danger")
    return redirect(url_for('event_page', event_id=event_id))
