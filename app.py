from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import joinedload
tugas_list = Tugas.query.join(Kelas).filter(
    Kelas.id.in_([k.id for k in semua_kelas])
).options(joinedload(Tugas.kelas)).all()
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import StringField, TextAreaField, SubmitField, DateField, SelectField, PasswordField
from wtforms.validators import DataRequired, Length
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, date
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'rahasia123'  # Ganti dengan yang lebih aman nanti
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///kelas.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'  # Folder untuk file upload
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)

# === LOGIN MANAGER ===
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# === MODEL USER (Guru/Siswa) ===
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'guru' atau 'siswa'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# === MODEL KELAS ===
class Kelas(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(100), nullable=False)
    deskripsi = db.Column(db.Text)
    tanggal_dibuat = db.Column(db.DateTime, default=datetime.utcnow)
    guru_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

# === MODEL TUGAS ===
class Tugas(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    judul = db.Column(db.String(200), nullable=False)
    deskripsi = db.Column(db.Text)
    deadline = db.Column(db.Date)
    kelas_id = db.Column(db.Integer, db.ForeignKey('kelas.id'), nullable=False)
    file_path = db.Column(db.String(200))  # Path file upload

    # TAMBAHKAN INI: Relasi ke Kelas
    kelas = db.relationship('Kelas', backref='tugas_list')

# === MODEL JADWAL (Untuk Pengingat) ===
class Jadwal(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    kelas_id = db.Column(db.Integer, db.ForeignKey('kelas.id'), nullable=False)
    hari = db.Column(db.Date, nullable=False)  # Tanggal jadwal
    jam_mulai = db.Column(db.String(10))  # e.g., '08:00'
    guru_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

# === BUAT DATABASE ===
with app.app_context():
    db.create_all()

# === FORMS ===
class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired()])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Login')

class KelasForm(FlaskForm):
    nama = StringField('Nama Kelas', validators=[DataRequired(), Length(min=1, max=100)])
    deskripsi = TextAreaField('Deskripsi')
    submit = SubmitField('Simpan')

class TugasForm(FlaskForm):
    judul = StringField('Judul Tugas', validators=[DataRequired(), Length(min=1, max=200)])
    deskripsi = TextAreaField('Deskripsi')
    deadline = DateField('Deadline', format='%Y-%m-%d', validators=[DataRequired()])
    file = FileField('Upload File (Opsional)', validators=[FileAllowed(['pdf', 'docx', 'txt'])])
    submit = SubmitField('Simpan Tugas')

class JadwalForm(FlaskForm):
    hari = DateField('Tanggal Jadwal', format='%Y-%m-%d', validators=[DataRequired()])
    jam_mulai = StringField('Jam Mulai (e.g., 08:00)', validators=[DataRequired()])
    submit = SubmitField('Tambah Jadwal')

# === LOGIN ===
@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and check_password_hash(user.password, form.password.data):
            login_user(user)
            flash('Login berhasil!', 'success')
            return redirect(url_for('dashboard'))
        flash('Username atau password salah!', 'error')
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))

# === HOME (Sekarang Redirect ke Login) ===
@app.route('/')
def home():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

# === DASHBOARD (Sesuai Role) ===
@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'guru':
        semua_kelas = Kelas.query.filter_by(guru_id=current_user.id).all()
        # Pengingat jadwal hari ini
        jadwal_hari_ini = Jadwal.query.filter(
            Jadwal.guru_id == current_user.id,
            Jadwal.hari == date.today()
        ).all()
        pengingat = [f"Kelas {j.kelas.nama} jam {j.jam_mulai}" for j in jadwal_hari_ini]
    else:  # Siswa
        semua_kelas = Kelas.query.join(User).filter(User.id == Kelas.guru_id).all()  # Asumsi siswa lihat semua kelas
        pengingat = []
    
    # FIX QUERY TUGAS: Join dengan Kelas supaya relasi 'kelas' ter-load
    tugas_list = Tugas.query.join(Kelas).filter(Kelas.id.in_([k.id for k in semua_kelas])).options(db.joinedload(Tugas.kelas)).all()
    
    return render_template('dashboard.html', kelas_list=semua_kelas, tugas_list=tugas_list, pengingat=pengingat, role=current_user.role)

# === TAMBAH KELAS (Hanya Guru) ===
@app.route('/tambah_kelas', methods=['GET', 'POST'])
@login_required
def tambah_kelas():
    if current_user.role != 'guru':
        flash('Hanya guru yang bisa tambah kelas!', 'error')
        return redirect(url_for('dashboard'))
    form = KelasForm()
    if form.validate_on_submit():
        kelas_baru = Kelas(nama=form.nama.data, deskripsi=form.deskripsi.data, guru_id=current_user.id)
        db.session.add(kelas_baru)
        db.session.commit()
        flash('Kelas ditambahkan!', 'success')
        return redirect(url_for('dashboard'))
    return render_template('tambah_kelas.html', form=form)

# === EDIT KELAS ===
@app.route('/edit_kelas/<int:kelas_id>', methods=['GET', 'POST'])
@login_required
def edit_kelas(kelas_id):
    if current_user.role != 'guru':
        return redirect(url_for('dashboard'))
    kelas = Kelas.query.get_or_404(kelas_id)
    if kelas.guru_id != current_user.id:
        flash('Bukan kelasmu!', 'error')
        return redirect(url_for('dashboard'))
    form = KelasForm(obj=kelas)
    if form.validate_on_submit():
        kelas.nama = form.nama.data
        kelas.deskripsi = form.deskripsi.data
        db.session.commit()
        flash('Kelas diupdate!', 'success')
        return redirect(url_for('dashboard'))
    return render_template('edit_kelas.html', form=form, kelas=kelas)

# === HAPUS KELAS ===
@app.route('/hapus_kelas/<int:kelas_id>')
@login_required
def hapus_kelas(kelas_id):
    if current_user.role != 'guru':
        return redirect(url_for('dashboard'))
    kelas = Kelas.query.get_or_404(kelas_id)
    if kelas.guru_id != current_user.id:
        flash('Bukan kelasmu!', 'error')
        return redirect(url_for('dashboard'))
    db.session.delete(kelas)
    db.session.commit()
    flash('Kelas dihapus!', 'success')
    return redirect(url_for('dashboard'))

# === TAMBAH TUGAS ===
@app.route('/tambah_tugas/<int:kelas_id>', methods=['GET', 'POST'])
@login_required
def tambah_tugas(kelas_id):
    if current_user.role != 'guru':
        return redirect(url_for('dashboard'))
    kelas = Kelas.query.get_or_404(kelas_id)
    if kelas.guru_id != current_user.id:
        return redirect(url_for('dashboard'))
    form = TugasForm()
    if form.validate_on_submit():
        filename = None
        if form.file.data:
            filename = secure_filename(form.file.data.filename)
            form.file.data.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        tugas_baru = Tugas(
            judul=form.judul.data,
            deskripsi=form.deskripsi.data,
            deadline=form.deadline.data,
            kelas_id=kelas_id,
            file_path=filename
        )
        db.session.add(tugas_baru)
        db.session.commit()
        flash('Tugas ditambahkan!', 'success')
        return redirect(url_for('dashboard'))
    return render_template('tambah_tugas.html', form=form, kelas=kelas)

# === DOWNLOAD FILE TUGAS ===
@app.route('/download/<filename>')
@login_required
def download(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# === TAMBAH JADWAL (Pengingat) ===
@app.route('/tambah_jadwal/<int:kelas_id>', methods=['GET', 'POST'])
@login_required
def tambah_jadwal(kelas_id):
    if current_user.role != 'guru':
        return redirect(url_for('dashboard'))
    kelas = Kelas.query.get_or_404(kelas_id)
    if kelas.guru_id != current_user.id:
        return redirect(url_for('dashboard'))
    form = JadwalForm()
    if form.validate_on_submit():
        jadwal_baru = Jadwal(
            kelas_id=kelas_id,
            hari=form.hari.data,
            jam_mulai=form.jam_mulai.data,
            guru_id=current_user.id
        )
        db.session.add(jadwal_baru)
        db.session.commit()
        flash('Jadwal ditambahkan! Pengingat akan muncul di dashboard.', 'success')
        return redirect(url_for('dashboard'))
    return render_template('tambah_jadwal.html', form=form, kelas=kelas)

if __name__ == '__main__':
    app.run(debug=True)