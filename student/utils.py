import calendar
from datetime import date, datetime, timedelta
from django.db.models import Sum
from django.utils import timezone
from common.models import Payment

DAY_MAP = {"mo": 0, "tu": 1, "we": 2, "th": 3, "thu": 3, "fr": 4, "fri": 4, "sa": 5, "su": 6, "sun": 6}
WEEKDAYS = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]
WEEKDAYS_SHORT = ["Dush", "Sesh", "Chor", "Pay", "Juma", "Shan", "Yak"]
MONTHS = ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"]
SOON_MINUTES = 60

def money(n):
    return f"{int(n):,}".replace(",", " ") + " so'm"

def fmt_date(d):
    return f"{d.day}-{MONTHS[d.month - 1].lower()}, {WEEKDAYS[d.weekday()]}"

def lesson_weekdays(group):
    return {DAY_MAP[x] for x in (group.lesson_days or "").lower().split() if x in DAY_MAP}

def days_label(group):
    return ", ".join(WEEKDAYS_SHORT[i] for i in sorted(lesson_weekdays(group)))

def parse_year_month(request):
    today = timezone.localdate()
    try:
        year = int(request.GET.get("year", today.year))
        month = int(request.GET.get("month", today.month))
    except (TypeError, ValueError):
        return today.year, today.month
    if not (1 <= month <= 12 and 2000 <= year <= 2100):
        return today.year, today.month
    return year, month

def lesson_state(group, now=None):
    now = now or timezone.localtime()
    today = now.date()
    info = {"group_id": group.id, "group": group.title, "time": f"{group.start_time:%H:%M}\n{group.end_time:%H:%M}"}
    days = lesson_weekdays(group)
    if not days:
        return {**info, "state": "none", "title": "Dars jadvali belgilanmagan", "date": "", "when": "9999"}
    if today >= group.date_started and today.weekday() in days:
        start = timezone.make_aware(datetime.combine(today, group.start_time))
        end = timezone.make_aware(datetime.combine(today, group.end_time))
        if now < start:
            soon = start - now <= timedelta(minutes=SOON_MINUTES)
            return {**info, "state": "soon" if soon else "today", "title": "Dars endi boshlanadi" if soon else "Bugun dars bor", "date": fmt_date(today), "when": today.isoformat()}
        if now < end:
            return {**info, "state": "live", "title": "Dars davom etyapti", "date": fmt_date(today), "when": today.isoformat()}
    first = max(today + timedelta(days=1), group.date_started)
    for i in range(7):
        d = first + timedelta(days=i)
        if d.weekday() in days:
            return {**info, "state": "next", "title": "Keyingi dars", "date": fmt_date(d), "when": d.isoformat()}

def best_lesson(groups):
    rank = {"live": 0, "soon": 1, "today": 2, "next": 3, "none": 4}
    states = [lesson_state(g) for g in groups]
    return min(states, key=lambda s: (rank[s["state"]], s["when"])) if states else None

def lesson_dates(group, year, month):
    days = lesson_weekdays(group)
    last = calendar.monthrange(year, month)[1]
    return [date(year, month, d) for d in range(1, last + 1) if date(year, month, d).weekday() in days and date(year, month, d) >= group.date_started]

def payment_info(profile, group, year, month):
    first = date(year, month, 1)
    paid = (Payment.objects.filter(student=profile, group=group, date__year=year, date__month=month).aggregate(s=Sum("amount"))["s"] or 0)
    price = group.price
    began = max(d for d in (profile.date_joined, group.date_started) if d)
    began = date(began.year, began.month, 1)
    if first < began:
        code, label = "na", "Bu oyda guruhda emassiz"
    elif first > timezone.localdate().replace(day=1) and paid == 0:
        code, label = "na", "Hali boshlanmagan oy"
    elif paid >= price:
        code, label = "paid", "To'langan"
    elif paid > 0:
        code, label = "partial", "To'liq to'lanmagan"
    else:
        code, label = "unpaid", "To'lanmagan"
    debt = max(price - paid, 0) if code in ("partial", "unpaid") else 0
    return {"status": code, "label": label, "price": money(price), "paid": money(paid), "debt": money(debt), "debt_value": debt}