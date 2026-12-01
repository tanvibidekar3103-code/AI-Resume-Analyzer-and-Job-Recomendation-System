from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
import os
import mysql.connector
import re
from nlp_engine import analyze_resume

app = Flask(__name__)
app.secret_key = 'secure_project_key_2026' 
app.config['UPLOAD_FOLDER'] = 'static/uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def get_db_connection():
    return mysql.connector.connect(
        host="localhost", user="root", password="", database="resume_analyzer"
    )

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        role = request.form['role']
        email = request.form['email']
        password = request.form['password']
        
        password_pattern = r'^(?=.*[A-Z])(?=.*\d)(?=.*[\W_]).{8,}$'
        if not re.match(password_pattern, password):
            return "Weak Password! Please go back and try again."
        
        hashed_pw = generate_password_hash(password) 
        conn = get_db_connection()
        cursor = conn.cursor()
        
        if role == 'candidate':
            cursor.execute("SELECT * FROM candidates WHERE email = %s", (email,))
            if cursor.fetchone():
                return "Email already registered! Go back and login."
            cursor.execute("INSERT INTO candidates (email, password) VALUES (%s, %s)", (email, hashed_pw))
            
        elif role == 'employer':
            company_name = request.form['name']
            cursor.execute("SELECT * FROM employers WHERE email = %s", (email,))
            if cursor.fetchone():
                return "Company Email already registered!"
            cursor.execute("INSERT INTO employers (company_name, email, password) VALUES (%s, %s, %s)", (company_name, email, hashed_pw))
            
        conn.commit()
        conn.close()
        return redirect(url_for('login'))
        
    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        role = request.form['role']
        email = request.form['email']
        password = request.form['password']
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        if role == 'candidate':
            cursor.execute("SELECT * FROM candidates WHERE email = %s", (email,))
            user = cursor.fetchone()
            if user and check_password_hash(user['password'], password):
                session['user_id'] = user['id']
                session['email'] = user['email']
                session['role'] = 'candidate'
                conn.close()
                return redirect(url_for('dashboard'))
                
        elif role == 'employer':
            cursor.execute("SELECT * FROM employers WHERE email = %s", (email,))
            employer = cursor.fetchone()
            if employer and check_password_hash(employer['password'], password):
                session['employer_id'] = employer['id']
                session['company_name'] = employer['company_name']
                session['role'] = 'employer'
                conn.close()
                return redirect(url_for('employer_dashboard'))
                
        conn.close()
        return "Invalid Credentials or Wrong Role Selected! Go back and try again."
        
    return render_template('login.html')

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form['email']
        role = request.form['role']
        new_password = request.form['new_password']
        
        password_pattern = r'^(?=.*[A-Z])(?=.*\d)(?=.*[\W_]).{8,}$'
        if not re.match(password_pattern, new_password):
            return "Weak Password! Must contain 1 uppercase, 1 number, 1 special symbol and min 8 chars."

        hashed_pw = generate_password_hash(new_password)
        conn = get_db_connection()
        cursor = conn.cursor()
        
        if role == 'candidate':
            cursor.execute("UPDATE candidates SET password = %s WHERE email = %s", (hashed_pw, email))
        elif role == 'employer':
            cursor.execute("UPDATE employers SET password = %s WHERE email = %s", (hashed_pw, email))
            
        conn.commit()
        conn.close()
        return "Password updated successfully! You can now <a href='/login'>Login here</a>."
        
    return render_template('forgot_password.html')

@app.route('/dashboard', methods=['GET', 'POST'])
def dashboard():
    if session.get('role') != 'candidate': 
        return redirect(url_for('login'))
        
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    if request.method == 'POST':
        if 'resume' not in request.files:
            return redirect(request.url)
        file = request.files['resume']
        
        custom_job = request.form.get('custom_job_title', '')
        job_skills = custom_job if custom_job else "Python, Java, Problem Solving, Communication"
        
        if file.filename != '':
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
            file.save(filepath)
            
            analysis_result = analyze_resume(filepath, job_skills)
            analysis_result['filename'] = file.filename
            
            if custom_job:
                cursor.execute("""
                    SELECT jobs.*, COALESCE(employers.company_name, 'Admin / Direct HR') AS company_name 
                    FROM jobs 
                    LEFT JOIN employers ON jobs.employer_id = employers.id 
                    WHERE jobs.title LIKE %s OR jobs.required_skills LIKE %s
                """, ('%' + custom_job + '%', '%' + custom_job + '%'))
                matched_jobs = cursor.fetchall()
                if not matched_jobs:
                    cursor.execute("""
                        SELECT jobs.*, COALESCE(employers.company_name, 'Admin / Direct HR') AS company_name 
                        FROM jobs 
                        LEFT JOIN employers ON jobs.employer_id = employers.id
                    """)
                    matched_jobs = cursor.fetchall()
            else:
                cursor.execute("""
                    SELECT jobs.*, COALESCE(employers.company_name, 'Admin / Direct HR') AS company_name 
                    FROM jobs 
                    LEFT JOIN employers ON jobs.employer_id = employers.id
                """)
                matched_jobs = cursor.fetchall()
            
            conn.close()
            return render_template('report.html', result=analysis_result, jobs=matched_jobs)
            
    cursor.execute("""
        SELECT jobs.*, COALESCE(employers.company_name, 'Admin / Direct HR') AS company_name 
        FROM jobs 
        LEFT JOIN employers ON jobs.employer_id = employers.id
    """)
    jobs = cursor.fetchall()
    conn.close()
    
    user_name = session['email'].split('@')[0].capitalize()
    return render_template('dashboard.html', jobs=jobs, username=user_name)

@app.route('/apply/<int:job_id>', methods=['POST'])
def apply_job(job_id):
    if session.get('role') != 'candidate':
        return redirect(url_for('login'))
    
    candidate_email = session['email']
    ats_score = float(request.form.get('ats_score', 0.0))
    resume_filename = request.form.get('resume_filename', 'resume.pdf')
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM applications WHERE job_id = %s AND candidate_email = %s", (job_id, candidate_email))
    if not cursor.fetchone():
        cursor.execute(
            "INSERT INTO applications (job_id, candidate_email, resume_filename, ats_score, status) VALUES (%s, %s, %s, %s, 'Pending')",
            (job_id, candidate_email, resume_filename, ats_score)
        )
        conn.commit()
    conn.close()
    
    return "SUCCESS"

@app.route('/employer/dashboard', methods=['GET', 'POST'])
def employer_dashboard():
    if session.get('role') != 'employer':
        return redirect(url_for('login'))
        
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        skills = request.form['skills']
        employer_id = session['employer_id']
        cursor.execute("INSERT INTO jobs (title, description, required_skills, employer_id) VALUES (%s, %s, %s, %s)", (title, description, skills, employer_id))
        conn.commit()
        return redirect(url_for('employer_dashboard'))
        
    cursor.execute("SELECT * FROM jobs WHERE employer_id = %s", (session['employer_id'],))
    company_jobs = cursor.fetchall()
    
    cursor.execute("""
        SELECT applications.*, jobs.title AS job_title 
        FROM applications 
        JOIN jobs ON applications.job_id = jobs.id 
        WHERE jobs.employer_id = %s
    """, (session['employer_id'],))
    applications = cursor.fetchall()
    
    conn.close()
    return render_template('employer_dashboard.html', jobs=company_jobs, applications=applications, company_name=session['company_name'])

@app.route('/employer/update-application/<int:app_id>', methods=['POST'])
def update_application(app_id):
    if session.get('role') != 'employer':
        return redirect(url_for('login'))
        
    status = request.form.get('status')
    message = request.form.get('employer_message')
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE applications SET status = %s, employer_message = %s WHERE id = %s",
        (status, message, app_id)
    )
    conn.commit()
    conn.close()
    return redirect(url_for('employer_dashboard'))

@app.route('/chat', methods=['GET', 'POST'])
def chat():
    if not session.get('email'):
        return redirect(url_for('login'))
    
    current_email = session['email']
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    if request.method == 'POST':
        receiver_email = request.form['receiver_email']
        message = request.form['message']
        cursor.execute(
            "INSERT INTO messages (sender_email, receiver_email, message) VALUES (%s, %s, %s)",
            (current_email, receiver_email, message)
        )
        conn.commit()
        return redirect(url_for('chat', receiver=receiver_email))
    
    if session.get('role') == 'employer':
        cursor.execute("""
            SELECT DISTINCT candidates.email, NULL AS company_name 
            FROM candidates 
            JOIN applications ON candidates.email = applications.candidate_email
            JOIN jobs ON applications.job_id = jobs.id
            WHERE jobs.employer_id = %s
        """, (session['employer_id'],))
    else:
        cursor.execute("""
            SELECT DISTINCT employers.email, employers.company_name 
            FROM employers 
            JOIN jobs ON employers.id = jobs.employer_id
        """)
    contacts = cursor.fetchall()
    
    receiver = request.args.get('receiver')
    messages = []
    if receiver:
        cursor.execute("""
            SELECT * FROM messages 
            WHERE (sender_email = %s AND receiver_email = %s) 
               OR (sender_email = %s AND receiver_email = %s)
            ORDER BY sent_at ASC
        """, (current_email, receiver, receiver, current_email))
        messages = cursor.fetchall()
        
    conn.close()
    return render_template('chat.html', contacts=contacts, messages=messages, active_receiver=receiver, role=session.get('role'))

@app.route('/admin-login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        if email == 'admin@project.com' and password == 'Admin@2026':
            session['is_admin'] = True
            return redirect(url_for('admin_panel'))
        else:
            return "Access Denied!"
    return render_template('admin_login.html')

@app.route('/admin', methods=['GET', 'POST'])
def admin_panel():
    if not session.get('is_admin'):
        return redirect(url_for('admin_login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        skills = request.form['skills']
        cursor.execute("INSERT INTO jobs (title, description, required_skills) VALUES (%s, %s, %s)", (title, description, skills))
        conn.commit()
        return redirect(url_for('admin_panel'))
    cursor.execute("SELECT * FROM jobs")
    jobs = cursor.fetchall()
    conn.close()
    return render_template('admin.html', jobs=jobs)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)