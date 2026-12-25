import os, secrets, uuid, re
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from io import StringIO, BytesIO
import csv
from urllib.parse import urlparse

import qrcode
from PIL import Image
from dotenv import load_dotenv
from flask import Flask, abort, flash, redirect, render_template, request, send_from_directory, url_for, jsonify
from flask_login import LoginManager, UserMixin, current_user, login_required, login_user, logout_user
from flask.sessions import SecureCookieSessionInterface
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

load_dotenv()
BASE = Path(__file__).resolve().parent

class RoleSessionInterface(SecureCookieSessionInterface):
    """Use a separate signed session cookie for each role portal URL prefix.

    Cookies intentionally use path='/' so the browser can send them on all portal
    requests; the interface selects only the cookie belonging to the requested
    portal. The cookies have different names, so signing in to one portal cannot
    overwrite another portal's login.
    """
    def _portal(self):
        path = request.path
        if path == '/admin' or path.startswith('/admin/'):
            return 'admin'
        if path == '/staff' or path.startswith('/staff/'):
            return 'staff'
        if path == '/student' or path.startswith('/student/'):
            return 'student'
        return 'public'

    def get_cookie_name(self, app):
        return f"{app.config.get('SESSION_COOKIE_NAME', 'session')}_{self._portal()}"

app = Flask(__name__)
app.session_interface = RoleSessionInterface()
app.config.update(
    SECRET_KEY=os.getenv('SECRET_KEY', 'dev-only-change-this-secret'),
    SQLALCHEMY_DATABASE_URI=os.getenv('DATABASE_URL', 'sqlite:///global_campus_fix.db'),
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    MAX_CONTENT_LENGTH=int(os.getenv('MAX_CONTENT_LENGTH', 50 * 1024 * 1024)),
    UPLOAD_FOLDER=str(BASE / os.getenv('UPLOAD_FOLDER', 'uploads')),
    ESCALATION_HOURS=int(os.getenv('ESCALATION_HOURS', '48')),
)
if app.config['SQLALCHEMY_DATABASE_URI'].startswith('postgres://'):
    app.config['SQLALCHEMY_DATABASE_URI'] = app.config['SQLALCHEMY_DATABASE_URI'].replace('postgres://', 'postgresql://', 1)
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
db = SQLAlchemy(app)
csrf = CSRFProtect(app)
login_manager = LoginManager(app); login_manager.login_view = None; login_manager.login_message = 'Please sign in to continue.'

@login_manager.unauthorized_handler
def role_aware_unauthorized():
    path = request.path
    if path == '/admin' or path.startswith('/admin/'):
        return redirect(url_for('admin_login', next=request.url))
    if path == '/staff' or path.startswith('/staff/'):
        return redirect(url_for('staff_login', next=request.url))
    return redirect(url_for('student_login', next=request.url))

ROOMS = [f'A{floor}{n:02d}' for floor in (1,2,3) for n in range(1,11)] + [f'C1{n:02d}' for n in range(1,21)]
FACILITIES = ['Auditorium','Seminar Hall','Waiting Area','NCC Room','Staff Room','Garden','Playground','Canteen','Canteen Washroom']
CATEGORIES = ['Electrical','Plumbing','Furniture','Cleanliness','Smart Class / Projector','Internet / Wi-Fi','Civil / Building','Other']
STATUSES = ['Pending','Assigned','In Progress','Work Completed','Resolved','Rejected']
DEPARTMENTS = ['Electrical Maintenance','Plumbing','Housekeeping','IT Support','Civil Maintenance','General Administration']
ALLOWED_EXT = {'jpg','jpeg','png','webp'}

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default='student', nullable=False)
    department = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    @property
    def is_staff(self): return self.role in ('staff','admin')
    def set_password(self, password): self.password_hash = generate_password_hash(password)
    def check_password(self, password): return check_password_hash(self.password_hash, password)

class ComplaintGroup(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(220), nullable=False)
    location = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(30), default='Pending')
    department = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Complaint(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    tracking_id = db.Column(db.String(24), unique=True, nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False)
    location = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(30), default='Pending', nullable=False)
    priority = db.Column(db.String(20), default='Normal')
    department = db.Column(db.String(100))
    assigned_to = db.Column(db.Integer, db.ForeignKey('user.id'))
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('complaint_group.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    due_at = db.Column(db.DateTime)
    resolved_at = db.Column(db.DateTime)
    escalated = db.Column(db.Boolean, default=False)
    student = db.relationship('User', foreign_keys=[student_id])
    assignee = db.relationship('User', foreign_keys=[assigned_to])
    group = db.relationship('ComplaintGroup', backref='complaints')
    photos = db.relationship('ComplaintPhoto', backref='complaint', cascade='all, delete-orphan')
    updates = db.relationship('ComplaintUpdate', backref='complaint', order_by='ComplaintUpdate.created_at.desc()', cascade='all, delete-orphan')

class ComplaintPhoto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(255), nullable=False)
    kind = db.Column(db.String(20), default='evidence')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaint.id'), nullable=False)

class ComplaintUpdate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    status = db.Column(db.String(30), nullable=False)
    message = db.Column(db.Text)
    # Required link: every status-history entry belongs to one complaint.
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaint.id'), nullable=False, index=True)
    actor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    actor = db.relationship('User')

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    message = db.Column(db.String(255), nullable=False)
    url = db.Column(db.String(255))
    read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id): return db.session.get(User, int(user_id))

PORTAL_ENDPOINTS = {
    'dashboard': {'admin':'admin_dashboard','staff':'staff_dashboard','student':'student_dashboard'},
    'login': {'admin':'admin_login','staff':'staff_login','student':'student_login'},
    'logout': {'admin':'admin_logout','staff':'staff_logout','student':'student_logout'},
    'complaint_detail': {'admin':'admin_complaint_detail','staff':'staff_complaint_detail','student':'student_complaint_detail'},
    'update_complaint': {'admin':'admin_update_complaint','staff':'staff_update_complaint'},
    'reopen_complaint': {'student':'student_reopen_complaint'},
    'new_complaint': {'student':'student_new_complaint'},
    'notifications': {'admin':'admin_notifications','staff':'staff_notifications','student':'student_notifications'},
    'uploaded_file': {'admin':'admin_uploaded_file','staff':'staff_uploaded_file','student':'student_uploaded_file'},
    'manage_users': {'admin':'manage_users'}, 'qr_page': {'admin':'qr_page'},
    'qr_image': {'admin':'qr_image'}, 'export_csv': {'admin':'export_csv'},
    'admin_live_data': {'admin':'admin_live_data'}, 'staff_dashboard': {'admin':'admin_staff_dashboard','staff':'staff_dashboard'},
    'student_dashboard': {'student':'student_dashboard'},
}

def portal_url(endpoint, **values):
    role = current_user.role if current_user.is_authenticated else 'student'
    target = PORTAL_ENDPOINTS.get(endpoint, {}).get(role, endpoint)
    return url_for(target, **values)

def role_notification_url(target):
    if not target or not current_user.is_authenticated:
        return target or '#'
    match = re.search(r'/complaint/(\d+)(?:$|[?#])', target)
    if not match:
        return target
    role = current_user.role
    endpoint = {'admin':'admin_complaint_detail','staff':'staff_complaint_detail','student':'student_complaint_detail'}.get(role)
    return url_for(endpoint, complaint_id=int(match.group(1))) if endpoint else '#'

@app.context_processor
def inject_globals():
    unread = Notification.query.filter_by(user_id=current_user.id, read=False).count() if current_user.is_authenticated else 0
    return dict(unread_notifications=unread, now=datetime.utcnow(), STATUSES=STATUSES, portal_url=portal_url, role_notification_url=role_notification_url)

def roles_required(*roles):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in roles: abort(403)
            return fn(*args, **kwargs)
        return wrapped
    return deco

def department_for(category):
    return {'Electrical':'Electrical Maintenance','Plumbing':'Plumbing','Furniture':'General Administration','Cleanliness':'Housekeeping','Smart Class / Projector':'IT Support','Internet / Wi-Fi':'IT Support','Civil / Building':'Civil Maintenance'}.get(category, 'General Administration')

def notify(user_id, message, complaint):
    if user_id:
        recipient = db.session.get(User, user_id)
        endpoint = {'admin':'admin_complaint_detail','staff':'staff_complaint_detail','student':'student_complaint_detail'}.get(recipient.role if recipient else 'student', 'student_complaint_detail')
        db.session.add(Notification(user_id=user_id, message=message, url=url_for(endpoint, complaint_id=complaint.id)))

def allowed_image(file):
    return bool(file and '.' in file.filename and file.filename.rsplit('.',1)[1].lower() in ALLOWED_EXT)

def save_images(files, complaint, kind='evidence'):
    valid = [f for f in files if f and f.filename]
    if len(valid) > 15: raise ValueError('Please upload no more than 15 photos at once.')
    for f in valid:
        if not allowed_image(f): raise ValueError('Only JPG, PNG and WEBP images are allowed.')
        name = secure_filename(f.filename)
        unique = f'{uuid.uuid4().hex}_{name}'
        path = Path(app.config['UPLOAD_FOLDER']) / unique
        f.save(path)
        try:
            with Image.open(path) as im:
                im.verify()
        except Exception:
            path.unlink(missing_ok=True); raise ValueError('One of the uploaded files is not a valid image.')
        db.session.add(ComplaintPhoto(filename=unique, kind=kind, complaint=complaint))

def is_manager(): return current_user.role == 'admin'
def can_view(c):
    return is_manager() or c.student_id == current_user.id or (current_user.role == 'staff' and c.assigned_to == current_user.id)

@app.route('/')
def index():
    stats = {'total':Complaint.query.count(),'resolved':Complaint.query.filter_by(status='Resolved').count(),'pending':Complaint.query.filter(Complaint.status.in_(['Pending','Assigned'])).count(),'progress':Complaint.query.filter_by(status='In Progress').count()}
    return render_template('index.html', stats=stats)

@app.route('/register', methods=['GET','POST'])
def register_legacy():
    return redirect(url_for('student_register'), code=302)

@app.route('/student/register', methods=['GET','POST'])
def student_register():
    if request.method == 'POST':
        name=request.form.get('name','').strip(); email=request.form.get('email','').strip().lower(); password=request.form.get('password','')
        if not name or len(password)<8: flash('Enter your name and a password of at least 8 characters.','danger')
        elif User.query.filter_by(email=email).first(): flash('This email is already registered.','danger')
        else:
            u=User(name=name,email=email,role='student'); u.set_password(password); db.session.add(u); db.session.commit(); login_user(u); flash('Account created. Welcome!','success'); return redirect(url_for('student_dashboard'))
    return render_template('auth.html', mode='register', portal_role='student')

@app.route('/login')
def login():
    return redirect(url_for('student_login'))

def _portal_login(expected_role):
    if request.method == 'POST':
        u=User.query.filter_by(email=request.form.get('email','').lower().strip()).first()
        if u and u.check_password(request.form.get('password','')) and u.role == expected_role:
            login_user(u)
            nxt=request.args.get('next','')
            if nxt.startswith('/') and not nxt.startswith('//') and not nxt.startswith('/login'):
                return redirect(nxt)
            return redirect(url_for({'admin':'admin_dashboard','staff':'staff_dashboard','student':'student_dashboard'}[expected_role]))
        flash('Incorrect email, password, or account role for this portal.','danger')
    return render_template('auth.html', mode='login', portal_role=expected_role)

@app.route('/admin/login', methods=['GET','POST'])
def admin_login(): return _portal_login('admin')

@app.route('/staff/login', methods=['GET','POST'])
def staff_login(): return _portal_login('staff')

@app.route('/student/login', methods=['GET','POST'])
def student_login(): return _portal_login('student')

@app.route('/logout', methods=['POST'])
@login_required
def logout(): logout_user(); flash('You have been signed out.','success'); return redirect(url_for('index'))

@app.route('/admin/logout', methods=['POST'])
@roles_required('admin')
def admin_logout(): logout_user(); flash('Admin signed out.','success'); return redirect(url_for('admin_login'))

@app.route('/staff/logout', methods=['POST'])
@roles_required('staff')
def staff_logout(): logout_user(); flash('Staff signed out.','success'); return redirect(url_for('staff_login'))

@app.route('/student/logout', methods=['POST'])
@roles_required('student')
def student_logout(): logout_user(); flash('Student signed out.','success'); return redirect(url_for('student_login'))

@app.route('/dashboard')
@login_required
def dashboard():
    return redirect(url_for('admin_dashboard' if current_user.role=='admin' else 'staff_dashboard' if current_user.role=='staff' else 'student_dashboard'))

@app.route('/student')
@roles_required('student')
def student_dashboard():
    complaints=Complaint.query.filter_by(student_id=current_user.id).order_by(Complaint.created_at.desc()).all()
    return render_template('student.html', complaints=complaints)

@app.route('/complaint/new', methods=['GET','POST'])
@roles_required('student')
def new_complaint():
    preset=request.args.get('location','')
    if request.method=='POST':
        title=request.form.get('title','').strip(); desc=request.form.get('description','').strip(); location=request.form.get('location',''); category=request.form.get('category','')
        if not title or not desc or location not in ROOMS+FACILITIES or category not in CATEGORIES: flash('Please complete all required fields with a valid location and category.','danger')
        else:
            try:
                group=ComplaintGroup.query.filter_by(location=location,category=category).filter(ComplaintGroup.status!='Resolved').order_by(ComplaintGroup.created_at.desc()).first()
                if not group:
                    group=ComplaintGroup(title=title,location=location,category=category,department=department_for(category)); db.session.add(group); db.session.flush()
                c=Complaint(tracking_id='GCF-'+datetime.utcnow().strftime('%y%m%d')+'-'+secrets.token_hex(3).upper(),title=title,description=desc,location=location,category=category,department=department_for(category),student_id=current_user.id,group=group,priority=request.form.get('priority','Normal') if request.form.get('priority') in ('Normal','High','Urgent') else 'Normal',due_at=datetime.utcnow()+timedelta(hours=app.config['ESCALATION_HOURS']))
                db.session.add(c); db.session.flush(); save_images(request.files.getlist('photos'),c)
                db.session.add(ComplaintUpdate(complaint=c,status='Pending',message='Complaint submitted.',actor_id=current_user.id))
                for admin_user in User.query.filter_by(role='admin').all():
                    notify(admin_user.id, f'New complaint {c.tracking_id} submitted at {c.location}.', c)
                db.session.commit()
                flash('Complaint submitted. Tracking ID: '+c.tracking_id,'success'); return redirect(portal_url('complaint_detail', complaint_id=c.id))
            except ValueError as e: db.session.rollback(); flash(str(e),'danger')
    return render_template('new_complaint.html', locations=ROOMS+FACILITIES,categories=CATEGORIES,preset=preset)

@app.route('/complaint/<int:complaint_id>')
@login_required
def complaint_detail(complaint_id):
    c=db.get_or_404(Complaint,complaint_id)
    if not can_view(c): abort(403)
    return render_template('detail.html', c=c, staff_users=User.query.filter_by(role='staff').all())

@app.route('/staff')
@roles_required('staff','admin')
def staff_dashboard():
    q=Complaint.query
    if current_user.role=='staff': q=q.filter_by(assigned_to=current_user.id)
    status=request.args.get('status'); location=request.args.get('location'); category=request.args.get('category')
    if status in STATUSES: q=q.filter_by(status=status)
    if location: q=q.filter_by(location=location)
    if category in CATEGORIES: q=q.filter_by(category=category)
    complaints=q.order_by(Complaint.created_at.desc()).all()
    return render_template('staff.html', complaints=complaints, locations=ROOMS+FACILITIES,categories=CATEGORIES)

@app.route('/complaint/<int:complaint_id>/update', methods=['POST'])
@roles_required('staff','admin')
def update_complaint(complaint_id):
    c=db.get_or_404(Complaint,complaint_id)
    if not can_view(c): abort(403)
    status=request.form.get('status')
    message=request.form.get('message','').strip()
    uploaded=[f for f in request.files.getlist('photos') if f and f.filename]
    if current_user.role == 'staff':
        if status not in ('In Progress','Work Completed') or c.assigned_to != current_user.id:
            abort(403)
        if status == 'Work Completed' and not uploaded:
            flash('Upload at least one after-repair photo before submitting work completion.','danger')
            return redirect(portal_url('complaint_detail', complaint_id=c.id))
        if status == 'Work Completed' and not message:
            flash('Add a short work completion note.','danger')
            return redirect(portal_url('complaint_detail', complaint_id=c.id))
    elif status not in STATUSES:
        abort(400)
    if current_user.role == 'admin' and status == 'Resolved':
        if c.status != 'Work Completed':
            flash('Staff must mark the work completed before admin can resolve it.','danger')
            return redirect(portal_url('complaint_detail', complaint_id=c.id))
        if not message:
            flash('Add an admin verification note before resolving.','danger')
            return redirect(portal_url('complaint_detail', complaint_id=c.id))
    if status == 'Rejected' and not message:
        flash('A reason is required when rejecting a complaint.','danger')
        return redirect(portal_url('complaint_detail', complaint_id=c.id))
    old=c.status
    if current_user.role == 'admin':
        selected=request.form.get('assigned_to','')
        if selected.isdigit():
            assignee=User.query.filter_by(id=int(selected),role='staff').first()
            if assignee:
                c.assigned_to=assignee.id
                c.department=assignee.department
                if c.status == 'Pending':
                    c.status='Assigned'
                    if status == 'Pending': status='Assigned'
        elif selected == '':
            c.assigned_to=None
        if request.form.get('department') in DEPARTMENTS and not c.assigned_to:
            c.department=request.form['department']
    c.status=status
    c.updated_at=datetime.utcnow()
    c.resolved_at=datetime.utcnow() if status=='Resolved' else None
    try:
        save_images(uploaded,c,'resolution' if status=='Work Completed' else 'evidence')
    except ValueError as e:
        db.session.rollback()
        flash(str(e),'danger')
        return redirect(portal_url('complaint_detail', complaint_id=c.id))
    db.session.add(ComplaintUpdate(complaint=c,status=status,message=message or f'Status changed from {old} to {status}.',actor_id=current_user.id))
    if c.student_id != current_user.id:
        notify(c.student_id,f'{c.tracking_id}: status updated to {status}.',c)
    if c.assigned_to and c.assigned_to != current_user.id:
        notify(c.assigned_to,f'{c.tracking_id}: status updated to {status}.',c)
    if status == 'Work Completed':
        for admin_user in User.query.filter_by(role='admin').all():
            notify(admin_user.id,f'{c.tracking_id}: staff reported work completed; verification required.',c)
    if c.group:
        active=[x.status for x in c.group.complaints if x.status!='Rejected']
        c.group.status='Resolved' if active and all(x=='Resolved' for x in active) else ('In Progress' if any(x in ('In Progress','Work Completed') for x in active) else 'Pending')
    db.session.commit()
    flash('Complaint updated successfully.','success')
    return redirect(portal_url('complaint_detail', complaint_id=c.id))


@app.route('/admin')
@roles_required('admin')
def admin_dashboard():
    total=Complaint.query.count(); statuses={s:Complaint.query.filter_by(status=s).count() for s in STATUSES}
    groups=ComplaintGroup.query.order_by(ComplaintGroup.created_at.desc()).limit(12).all()
    latest=Complaint.query.order_by(Complaint.created_at.desc()).limit(12).all()
    by_dept=[(d,Complaint.query.filter_by(department=d).count()) for d in DEPARTMENTS]
    overdue=Complaint.query.filter(Complaint.due_at<datetime.utcnow(),Complaint.status.notin_(['Resolved','Rejected'])).count()
    return render_template('admin.html',total=total,statuses=statuses,groups=groups,latest=latest,by_dept=by_dept,overdue=overdue,users=User.query.filter_by(role='staff').all())

@app.route('/admin/live-data')
@roles_required('admin')
def admin_live_data():
    # Polling endpoint: refresh dashboard data without reloading the page.
    total=Complaint.query.count()
    statuses={s:Complaint.query.filter_by(status=s).count() for s in STATUSES}
    latest=Complaint.query.order_by(Complaint.created_at.desc()).limit(12).all()
    rows=[]
    for c in latest:
        rows.append({
            'id': c.id, 'tracking_id': c.tracking_id, 'title': c.title,
            'location': c.location, 'category': c.category,
            'department': c.department or 'Unassigned', 'student': c.student.name,
            'status': c.status, 'created_at': c.created_at.strftime('%d %b %Y, %I:%M %p'),
            'url': url_for('admin_complaint_detail', complaint_id=c.id),
        })
    return jsonify({'total': total, 'statuses': statuses, 'latest': rows})

@app.route('/admin/users', methods=['GET','POST'])
@roles_required('admin')
def manage_users():
    if request.method=='POST':
        name=request.form.get('name','').strip(); email=request.form.get('email','').strip().lower(); password=request.form.get('password',''); role=request.form.get('role'); dept=request.form.get('department')
        if not name or not email or len(password)<8 or role not in ('staff','admin') or User.query.filter_by(email=email).first(): flash('Check the details. Password must be at least 8 characters and email must be unique.','danger')
        else:
            u=User(name=name,email=email,role=role,department=dept if role=='staff' else None); u.set_password(password); db.session.add(u); db.session.commit(); flash('User created.','success'); return redirect(url_for('manage_users'))
    return render_template('users.html',users=User.query.order_by(User.created_at.desc()).all())


@app.route('/complaint/<int:complaint_id>/reopen', methods=['POST'])
@roles_required('student')
def reopen_complaint(complaint_id):
    c=db.get_or_404(Complaint,complaint_id)
    if c.student_id != current_user.id: abort(403)
    if c.status != 'Resolved': flash('Only resolved complaints can be reopened.','danger')
    else:
        c.status='In Progress'; c.resolved_at=None; c.updated_at=datetime.utcnow()
        msg=request.form.get('message','').strip() or 'Student requested that this complaint be reopened.'
        db.session.add(ComplaintUpdate(complaint=c,status='In Progress',message=msg,actor_id=current_user.id))
        if c.assigned_to: notify(c.assigned_to,f'{c.tracking_id} has been reopened by the student.',c)
        for a in User.query.filter_by(role='admin').all(): notify(a.id,f'{c.tracking_id} has been reopened by the student.',c)
        db.session.commit(); flash('Reopen request submitted.','success')
    return redirect(portal_url('complaint_detail', complaint_id=c.id))

@app.route('/admin/export.csv')
@roles_required('admin')
def export_csv():
    output=StringIO(); writer=csv.writer(output)
    writer.writerow(['Tracking ID','Title','Location','Category','Status','Priority','Department','Student','Created at','Resolved at'])
    for c in Complaint.query.order_by(Complaint.created_at.desc()).all():
        writer.writerow([c.tracking_id,c.title,c.location,c.category,c.status,c.priority,c.department,c.student.name,c.created_at.isoformat(),c.resolved_at.isoformat() if c.resolved_at else ''])
    from flask import Response
    return Response(output.getvalue(),mimetype='text/csv',headers={'Content-Disposition':'attachment; filename=global-campus-fix-complaints.csv'})

@app.route('/notifications')
@login_required
def notifications():
    items=Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).all()
    for n in items: n.read=True
    db.session.commit(); return render_template('notifications.html',items=items)

@app.route('/admin/qr')
@roles_required('admin')
def qr_page(): return render_template('qr.html',locations=ROOMS+FACILITIES)

@app.route('/admin/qr/<path:location>.png')
def qr_image(location):
    if location not in ROOMS+FACILITIES: abort(404)
    target=url_for('student_new_complaint',location=location,_external=True)
    img=qrcode.make(target); from io import BytesIO
    out=BytesIO(); img.save(out,format='PNG'); out.seek(0)
    from flask import send_file
    return send_file(out,mimetype='image/png',download_name=f'{location}-Global-Campus-Fix.png')

@app.route('/uploads/<path:filename>')
@login_required
def uploaded_file(filename):
    photo=ComplaintPhoto.query.filter_by(filename=filename).first_or_404()
    if not can_view(photo.complaint): abort(403)
    return send_from_directory(app.config['UPLOAD_FOLDER'],filename)

@app.cli.command('run-escalations')
def run_escalations():
    """Run periodically from cron/host scheduler; safe to run repeatedly."""
    with app.app_context():
        due=Complaint.query.filter(Complaint.due_at<datetime.utcnow(),Complaint.status.notin_(['Resolved','Rejected']),Complaint.escalated.is_(False)).all()
        for c in due:
            c.escalated=True
            admins=User.query.filter_by(role='admin').all()
            for a in admins: notify(a.id,f'OVERDUE: {c.tracking_id} at {c.location} needs attention.',c)
            db.session.add(ComplaintUpdate(complaint=c,status=c.status,message='Automatically escalated because the resolution deadline passed.',actor_id=admins[0].id if admins else c.student_id))
        db.session.commit(); print(f'Escalated {len(due)} overdue complaints.')

# Role-prefixed aliases ensure every authenticated page selects its own session cookie.
# Existing legacy routes remain for backward compatibility, while all portal UI links
# use these explicit role paths.
app.add_url_rule('/admin/complaints', endpoint='admin_staff_dashboard', view_func=staff_dashboard, methods=['GET'])
app.add_url_rule('/admin/complaint/<int:complaint_id>', endpoint='admin_complaint_detail', view_func=complaint_detail, methods=['GET'])
app.add_url_rule('/staff/complaint/<int:complaint_id>', endpoint='staff_complaint_detail', view_func=complaint_detail, methods=['GET'])
app.add_url_rule('/student/complaint/<int:complaint_id>', endpoint='student_complaint_detail', view_func=complaint_detail, methods=['GET'])
app.add_url_rule('/admin/complaint/<int:complaint_id>/update', endpoint='admin_update_complaint', view_func=update_complaint, methods=['POST'])
app.add_url_rule('/staff/complaint/<int:complaint_id>/update', endpoint='staff_update_complaint', view_func=update_complaint, methods=['POST'])
app.add_url_rule('/student/complaint/new', endpoint='student_new_complaint', view_func=new_complaint, methods=['GET','POST'])
app.add_url_rule('/student/complaint/<int:complaint_id>/reopen', endpoint='student_reopen_complaint', view_func=reopen_complaint, methods=['POST'])
app.add_url_rule('/admin/notifications', endpoint='admin_notifications', view_func=notifications, methods=['GET'])
app.add_url_rule('/staff/notifications', endpoint='staff_notifications', view_func=notifications, methods=['GET'])
app.add_url_rule('/student/notifications', endpoint='student_notifications', view_func=notifications, methods=['GET'])
app.add_url_rule('/admin/uploads/<path:filename>', endpoint='admin_uploaded_file', view_func=uploaded_file, methods=['GET'])
app.add_url_rule('/staff/uploads/<path:filename>', endpoint='staff_uploaded_file', view_func=uploaded_file, methods=['GET'])
app.add_url_rule('/student/uploads/<path:filename>', endpoint='student_uploaded_file', view_func=uploaded_file, methods=['GET'])

@app.errorhandler(413)
def too_large(e): flash('Upload too large. Please keep the total request under 50 MB.','danger'); return redirect(request.referrer or url_for('dashboard'))
@app.errorhandler(403)
def forbidden(e): return render_template('error.html',code=403,message='You do not have permission to view this page.'),403

@app.cli.command('init-db')
def init_db():
    db.create_all(); seed_data(); print('Database initialized.')

def seed_data():
    if User.query.filter_by(email='admin@campusfix.local').first(): return
    demo=[('Demo Admin','admin@campusfix.local','Admin@12345','admin',None),('Demo Student','student@campusfix.local','Student@12345','student',None),('IT Staff','itstaff@campusfix.local','Staff@12345','staff','IT Support'),('Electrical Staff','electrical@campusfix.local','Staff@12345','staff','Electrical Maintenance')]
    for name,email,pw,role,dept in demo:
        u=User(name=name,email=email,role=role,department=dept); u.set_password(pw); db.session.add(u)
    db.session.commit()

with app.app_context():
    db.create_all()
    if os.getenv('BOOTSTRAP_DEMO_DATA','true').lower()=='true': seed_data()

if __name__=='__main__': app.run(host='127.0.0.1',port=int(os.getenv('PORT','5000')),debug=os.getenv('FLASK_DEBUG','false').lower()=='true')
