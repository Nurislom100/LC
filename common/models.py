from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils.translation import gettext_lazy as _
from django.core.validators import MaxValueValidator, MinValueValidator
from helpers.models import BaseModel
from django.db.models import CASCADE
from datetime import date 
from django.conf import settings
from datetime import timedelta
from django.utils import timezone
import os
import pymupdf  # pip install pymupdf
from django.core.files.base import ContentFile

from helpers.credentials import encrypt_password, decrypt_password, normalize_login


class BaseUser(AbstractUser):
    ROLE_CHOICES = [
        ('manager', 'Manager'), ('teacher', 'Teacher'),
        ('reception', 'Reception'), ('accountant', 'Accountant'),
        ('student', 'Student'),                      # YANGI
    ]
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, blank=True, null=True)
    enc_password = models.TextField(blank=True, default="")          # YANGI
    credentials_updated = models.BooleanField(default=False)         # YANGI: birinchi kirish eslatmasi
    plain_password_enc = models.TextField(blank=True, default="")
    must_change_credentials = models.BooleanField(default=False)

    def set_credentials(self, username, raw_password):
        """O'quvchi uchun login/parolni saqlaydi (hash + shifrlangan nusxa)"""
        self.username = normalize_login(username)
        raw_password = normalize_login(raw_password)
        self.set_password(raw_password)
        self.enc_password = encrypt_password(raw_password)
        self.save()

    def get_plain_password(self):
        return decrypt_password(self.enc_password)

class Student(BaseModel):
    ...
    user = models.ForeignKey(                                          # YANGI
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="student_profiles",
    )
    
class Informations(models.Model):
    VILOYAT_CHOICES = [
        ('tashkent', 'Toshkent'),
        ('andijon', 'Andijon'),
        ('buxoro', 'Buxoro'),
        ('fargona', 'Farg‘ona'),
        ('jizzax', 'Jizzax'),
        ('namangan', 'Namangan'),
        ('navoiy', 'Navoiy'),
        ('qashqadaryo', 'Qashqadaryo'),
        ('samarqand', 'Samarqand'),
        ('sirdaryo', 'Sirdaryo'),
        ('surxondaryo', 'Surxondaryo'),
        ('xorazm', 'Xorazm'),
    ]

    name = models.CharField(_("Name"), max_length=255,)
    tg_admin = models.CharField(_("Admin"), max_length=100)
    tg_channel = models.CharField(_("Telegram Kanal"), max_length=100)
    instagram = models.CharField(_("Instagram"), max_length=100)
    phone = models.CharField(_("Phone"), max_length=100)
    logo = models.FileField(_("logos"), upload_to='logos/', null=True, blank=True)
    regions = models.CharField(_("Region"), max_length=100, choices=VILOYAT_CHOICES)

    class Meta:
        db_table = "Informations"
        verbose_name = _("Informations")
        verbose_name_plural = _("Informations")

    def __str__(self):
        return self.tg_admin

    @staticmethod
    def _build_url(value, base):
        """Username yoki to'liq link kelsa ham to'g'ri link qaytaradi."""
        value = (value or "").strip()
        if not value:
            return ""
        if value.startswith(("http://", "https://")):
            return value
        return base + value.lstrip("@/")

    @property
    def tg_admin_url(self):
        return self._build_url(self.tg_admin, "https://t.me/")

    @property
    def tg_channel_url(self):
        return self._build_url(self.tg_channel, "https://t.me/")

    @property
    def instagram_url(self):
        return self._build_url(self.instagram, "https://www.instagram.com/")


class Teacher(BaseModel):
    status_choices = [
        ("Active", "Active"),
        ("Archive", "Archive")
    ]
    type_choice = [
        ("Precent", "Precent"),
        ("Group by", "Group by"),
        ("Student by", "Student by"),   # YANGI
    ]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True)
    full_name = models.CharField(_("full name"), max_length=256)
    birth_date = models.DateField(_("birth date"))
    course = models.ForeignKey("common.Course", on_delete=models.SET_NULL, verbose_name="course", related_name="teachers", null=True, blank=False)
    phone = models.CharField(_("phone"), max_length=256)
    type = models.CharField(_("type"), max_length=100, choices=type_choice)
    salary = models.CharField(
        _("salary"), max_length=100,
        help_text="Foiz: '20%', Fix summa (guruh uchun): '500000', Fix summa (o'quvchi boshiga): '200000'"
    )
    address = models.CharField(_("address"), max_length=256)
    status = models.CharField(_("status"), max_length=256, choices=status_choices)

    class Meta:
        db_table = "teachers"
        verbose_name = _("teacher")
        verbose_name_plural = _("teachers")

    def __str__(self):
        return self.full_name

    def get_salary_percent(self):
        """Foiz miqdorini olish (Precent uchun)"""
        if self.type == "Precent" and '%' in str(self.salary):
            try:
                return float(str(self.salary).replace('%', '').strip())
            except:
                return 0
        return 0

    def get_fixed_salary(self):
        """Fix summa olish (Group by uchun)"""
        if self.type == "Group by":
            try:
                return float(str(self.salary).replace(',', '').replace(' ', '').strip())
            except:
                return 0
        return 0

    def get_student_salary(self):
        """Bir o'quvchi boshiga belgilangan summa (Student by uchun)"""
        if self.type == "Student by":
            try:
                return float(str(self.salary).replace(',', '').replace(' ', '').strip())
            except:
                return 0
        return 0

    def calculate_monthly_salary(self, group):
        """
        Oylik maoshni hisoblash (joriy oy bo'yicha)

        Args:
            group: Group obyekti

        Returns:
            dict: Hisoblangan oylik va detallari
        """
        result = {
            'monthly_salary': 0,
            'type': self.type,
            'salary': self.salary,
            'details': {}
        }

        if self.type == "Group by":
            # O'zgarishsiz: to'liq belgilangan summa
            result['monthly_salary'] = self.get_fixed_salary()
            result['details'] = {
                'description': f"Fixed salary for group: {self.salary}"
            }
            return result

        # Precent va Student by uchun: shu oyda to'lov qilgan (kamida 1 ta Payment yozuvi
        # bo'lgan) o'quvchilar soni asos bo'ladi, summasi qancha bo'lishidan qat'i nazar.
        today = date.today()
        paid_students_count = (
            group.payments
            .filter(date__year=today.year, date__month=today.month)
            .values('student')
            .distinct()
            .count()
        )
        total_students = group.students.filter().count()

        if self.type == "Precent":
            group_price = group.price
            percent = self.get_salary_percent()

            total_payment = paid_students_count * group_price
            monthly_salary = (total_payment * percent) / 100

            result['monthly_salary'] = monthly_salary
            result['details'] = {
                'students_count': total_students,
                'paid_students_count': paid_students_count,
                'group_price': group_price,
                'total_payment': total_payment,
                'percent': percent,
                'calculation': f"{paid_students_count}/{total_students} students × {group_price:,} so'm = {total_payment:,} so'm × {percent}% = {monthly_salary:,.1f} so'm"
            }

        elif self.type == "Student by":
            per_student = self.get_student_salary()
            monthly_salary = paid_students_count * per_student

            result['monthly_salary'] = monthly_salary
            result['details'] = {
                'students_count': total_students,
                'paid_students_count': paid_students_count,
                'per_student': per_student,
                'calculation': f"{paid_students_count}/{total_students} students × {per_student:,} so'm = {monthly_salary:,} so'm"
            }

        return result


def cv_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"cvs/teacher_{instance.teacher_id}{ext}"


class TeacherCV(BaseModel):
    teacher = models.OneToOneField(
        "Teacher",
        on_delete=models.CASCADE,
        related_name="cv",
        verbose_name=_("teacher"),
    )
    file = models.FileField(_("file"), upload_to=cv_upload_path)
    preview = models.ImageField(_("preview"), upload_to="cv_previews/", blank=True)

    class Meta:
        db_table = "teacher_cvs"
        verbose_name = _("teacher cv")
        verbose_name_plural = _("teacher cvs")

    def __str__(self):
        return f"{self.teacher.full_name} CV"

    def save(self, *args, **kwargs):
        # Eski fayl va previewni o'chirish (yangi fayl yuklanganda)
        if self.pk:
            old = TeacherCV.objects.filter(pk=self.pk).first()
            if old and old.file and old.file.name != self.file.name:
                old.file.delete(save=False)
                if old.preview:
                    old.preview.delete(save=False)

        super().save(*args, **kwargs)
        self._make_preview()

    def _make_preview(self):
        ext = os.path.splitext(self.file.name)[1].lower()

        if ext == ".pdf":
            with fitz.open(self.file.path) as doc:
                png = doc[0].get_pixmap(matrix=fitz.Matrix(1.5, 1.5)).tobytes("png")
            self.preview.save(f"cv_{self.teacher_id}.png", ContentFile(png), save=False)
        else:
            # jpg/png bo'lsa, faylning o'zi preview bo'ladi
            self.preview.name = self.file.name

        super(TeacherCV, self).save(update_fields=["preview"])



class Course(BaseModel):
    title = models.CharField(_("title"), max_length=256)
    description = models.TextField(_("description"), null=True, blank=True)
    price = models.CharField(_("price"), max_length=100)
    duration = models.CharField(_("duration"), max_length=256)

    class Meta:
        db_table = "courses"
        verbose_name = _("course")
        verbose_name_plural = _("courses")

    def __str__(self):
        return self.title

class Group(BaseModel):
    day_choices = [
        ("mo we fri", "Mon Wed Fri"),
        ("tu thu sa", "Tu Thu Sat"),
    ]
    status_choices = [
        ("Active", "Active"),
        ("Finished", "Finished"),
    ]
    
    title = models.CharField(_("title"), max_length=256)
    course = models.ForeignKey("common.Course", on_delete=models.SET_NULL, verbose_name="course", related_name="groups", null=True, blank=False)
    price = models.IntegerField(_("price"))
    room = models.ForeignKey("common.Classroom", on_delete=models.SET_NULL, null=True, blank=False)
    teacher = models.ForeignKey("common.Teacher", on_delete=models.SET_NULL, verbose_name="teacher", related_name="groups", null=True, blank=False)
    lesson_days = models.CharField(_("lesson days"), max_length=256, choices=day_choices)
    start_time = models.TimeField(_("start_time"))
    end_time = models.TimeField(_("end_time"))
    date_started = models.DateField("date")
    status = models.CharField(_("status"), max_length=256, choices=status_choices, default="Active") 

    class Meta:
        db_table = "groups"
        verbose_name = _("group")
        verbose_name_plural = _("groups")

    def __str__(self):
        return self.title
    
    def get_active_students_count(self):
        """Faol o'quvchilar soni"""
        return self.students.filter(status="Active").count()
    
    def get_total_payment(self):
        """Umumiy to'lovlar (faol o'quvchilar × price)"""
        return self.get_active_students_count() * self.price
    
    def get_teacher_monthly_salary(self):
        """Teacher oyligini hisoblash"""
        if self.teacher:
            return self.teacher.calculate_monthly_salary(self)
        return {
            'monthly_salary': 0,
            'type': None,
            'salary': None,
            'details': {'error': 'No teacher assigned'}
        }


class Student(BaseModel):
    status_choices = [
        ("Active", _("Active")),
        ("Archive", _("Archive")),

    ]
    full_name = models.CharField(_("full name"), max_length=256)
    group = models.ForeignKey("common.Group", on_delete=models.CASCADE, verbose_name="group", related_name="students")
    birth_date = models.DateField(_("birth date"))
    phone = models.CharField(_("phone"), max_length=256)
    address = models.CharField(_("address"), max_length=256)
    balance = models.IntegerField(_("balance"))
    date_joined = models.DateField(_("joined"), null=True, blank=True,  default=date.today)
    status = models.CharField(_("status"), max_length=256, choices=status_choices, default="Active")
    user = models.ForeignKey(
    "common.BaseUser", null=True, blank=True,
    on_delete=models.SET_NULL, related_name="student_rows",
    )
    class Meta:
        db_table = "students"
        verbose_name = _("student")
        verbose_name_plural = _("students")

    def __str__(self):
        return self.full_name



class Payment(models.Model):
    student = models.ForeignKey("Student",on_delete=models.CASCADE,related_name='payments')
    group = models.ForeignKey("Group",on_delete=models.CASCADE,related_name='payments',null=True,blank=True)
    amount = models.PositiveIntegerField(_("amount"))
    date = models.DateField(_("date"), default=date.today)
    debt = models.PositiveIntegerField(_("debt"), default=0)

    class Meta:
        db_table = "payment"
        verbose_name = "payment"
        verbose_name_plural = "payments"

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        student = self.student
        group_fee = self.group.price if self.group else 0

        if is_new:
            # Amount avtomatik to'lovga teng bo'lishi mumkin
            if not self.amount:
                self.amount = group_fee

            # Agar to'lov yetarli bo'lmasa, debt hisoblash
            if self.amount < group_fee:
                self.debt = group_fee - self.amount
            else:
                self.debt = 0

            # Student balance kamayadi (faqat to'langan miqdor)
            student.balance -= self.amount

        else:
            # Payment update qilinsa
            old = Payment.objects.get(pk=self.pk)
            diff = self.amount - old.amount
            student.balance -= diff

        student.save()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        # Payment o‘chirilsa balansni qaytarish
        student = self.student
        student.balance += self.amount
        if hasattr(student, 'debt'):
            student.debt += self.amount
        student.save()
        super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.student}"


class Attendance(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="attendances", null=True, blank=True)
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="attendances", null=True, blank=True)
    date_time = models.DateField()
    is_present = models.BooleanField(blank=True , null=True)

    class Meta:
        unique_together = ("student","group","date_time") 
        ordering = ["-date_time"]

    def __str__(self):
        return f"{self.student.full_name} - {self.date_time} - {'Bor' if self.is_present else 'Yo‘q'}"

class Lead(BaseModel):
    status_choices = [
        (_("Request"), _("Request")),
        (_("Trial"), _("Trial")),
        (_("In group"), _("In group")),
    ]
    full_name = models.CharField(_("full name"), max_length=256)
    birth_date = models.DateField(_("birth date"))
    phone = models.CharField(_("phone"), max_length=256)
    address = models.CharField(_("address"), max_length=256)
    interested_course = models.ForeignKey("common.Course", on_delete=models.SET_NULL, verbose_name="interested course", related_name="leads", null=True) 
    status = models.CharField(_("status"), max_length=256, choices=status_choices)
    date_joined = models.DateField(_("joined"), null=True, blank=True,  default=date.today)

    class Meta:
        db_table = "leads"
        verbose_name = _("lead")
        verbose_name_plural = _("leads")

    def __str__(self):
        return self.full_name




class Grade(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    group = models.ForeignKey(Group, on_delete=models.CASCADE)
    date_time = models.DateField()
    grade = models.PositiveSmallIntegerField(default=0)

class Classroom(models.Model):
    name = models.CharField(_("name"), max_length=100)
    capacity = models.CharField(_("capacity"), max_length=100)
    
    def __str__(self):
        return self.name
    

class Employee(BaseModel):
    ROLE_CHOICES = [
        ('Administrator', 'Administrator'),
        ('Accountant', 'Accountant'),
        ('Receptionist', 'Receptionist'),
    ]
    full_name = models.CharField(_("full name"), max_length=256)
    birth_date = models.DateField(_("birth date"), null=True, blank=True)
    phone = models.CharField(_("phone"), max_length=256)
    date_joined = models.DateField(_("joined"), null=True, blank=True,  default=date.today)
    salary = models.PositiveIntegerField(_("Monthly Salary"))
    role = models.CharField(_("status"), max_length=256, choices=ROLE_CHOICES)

    class Meta:
        db_table = "Employee"
        verbose_name = _("Employee")
        verbose_name_plural = _("Employee")

    def __str__(self):
        return self.full_name
    
class Wages(models.Model):
    ROLE_CHOICES = Employee.ROLE_CHOICES 
    status_method =[
        ('Bank Card', 'Bank Card'),
        ('Cash', 'Cash'),
    ]
    role = models.CharField(max_length=256, choices=ROLE_CHOICES)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name='payments')
    method = models.CharField(_("status"), max_length=100, choices=status_method)
    amount = models.PositiveIntegerField()
    date = models.DateField(_("date"), default=date.today)

    def __str__(self):
        return f"{self.employee.full_name} - {self.amount}"
    
class TeacherSalary(models.Model):
    PAYMENT_TYPE_CHOICES = [
        ('Cash', 'Cash (Naqd)'),
        ('Bank Card', 'Bank Card'),
    ]
    
    course = models.ForeignKey(Course, on_delete=models.CASCADE, verbose_name="Kurs", related_name="teacher_salaries")
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE, verbose_name="O'qituvchi", related_name="salaries")
    group = models.ForeignKey(Group, on_delete=models.SET_NULL, verbose_name="Guruh", related_name="teacher_salaries", null=True, blank=True)  # <-- Bu qo'shish kerak
    amount = models.DecimalField(_("To'lov miqdori"), max_digits=15, decimal_places=2, help_text="So'mda")
    type = models.CharField(_("To'lov turi"), max_length=20, choices=PAYMENT_TYPE_CHOICES, default='cash')
    date = models.DateField(_("To'lov sanasi"),default=date.today)
    
    class Meta:
        db_table = "teacher_salaries"
        verbose_name = _("Teacher Salary")
        verbose_name_plural = _("Teacher Salaries")
        ordering = ['-date']
    
    def __str__(self):
        return f"{self.teacher.full_name} - {self.date} - {self.amount:,} so'm" 

class Debt(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    phone = models.CharField(_("phone"), max_length=256)
    amount = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.student.name} - {self.amount}"
    

class Notification(models.Model):
    
    ROLE_CHOICES = [('manager', 'Manager'), ('teacher', 'Teacher'), ('reception', 'Reception'),('accountant', 'Accountant'),]
    MESSAGE_TYPE_CHOICES = [('attendance', 'Attendance (Davomat)'), ('baholash', 'Baholash'), ('payment', 'Payment (To\'lov)')]
    STATUS_CHOICES = [('pending', 'Pending'), ('sent', 'Sent'), ('failed', 'Failed')]
    
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, 
                              related_name='sent_notifications')
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, 
                                 related_name='received_notifications')
    recipient_role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    course = models.ForeignKey('Course', on_delete=models.SET_NULL, null=True, blank=True)
    message_type = models.CharField(max_length=20, choices=MESSAGE_TYPE_CHOICES, 
                                   null=True, blank=True)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'notifications'
        verbose_name = 'Notification'
        verbose_name_plural = 'Notifications'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read']),
            models.Index(fields=['status', 'created_at']),
        ]
    
    def __str__(self):
        return f"{self.sender.username} → {self.recipient.username}"
    
    def mark_as_read(self):
        self.is_read = True
        self.save()
    
    def mark_as_sent(self):
        self.status = 'sent'
        self.save()
