import os
import datetime
from zoneinfo import ZoneInfo
import ephem
import requests

TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
EVENT_NAME = os.environ.get("GITHUB_EVENT_NAME", "")
WARSAW_TZ = ZoneInfo("Europe/Warsaw")
TARGET_PL_HOUR = 19  # Stała godzina wysyłki według czasu w Polsce (19:00)

def send_telegram_message(text):
    host = "https://" + "api." + "telegram.org"
    url = f"{host}/bot{TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "Markdown"
    }
    response = requests.post(url, json=payload)
    response.raise_for_status()

def to_pl(ephem_date):
    return ephem_date.datetime().replace(tzinfo=datetime.timezone.utc).astimezone(WARSAW_TZ)

def format_dt(dt):
    return dt.strftime("%d.%m.%Y o godz. %H:%M")

def format_countdown(target_dt, now_dt):
    diff = target_dt - now_dt
    total_seconds = int(diff.total_seconds())
    if total_seconds <= 0:
        return "teraz!"
    days = total_seconds // 86400
    hours = (total_seconds % 86400) // 3600
    minutes = (total_seconds % 3600) // 60
    if days > 0:
        return f"za {days} dni, {hours} godz. i {minutes} min"
    return f"za {hours} godz. i {minutes} min"

def get_next_scheduled_update(now_pl):
    next_run = now_pl.replace(hour=TARGET_PL_HOUR, minute=0, second=0, microsecond=0)
    if now_pl >= next_run - datetime.timedelta(minutes=5):
        next_run += datetime.timedelta(days=1)
    return next_run

def get_current_phase_info(now_pl, illumination, prev_new, next_new, prev_full, next_full):
    if abs((now_pl - prev_full).total_seconds()) <= 43200 or abs((next_full - now_pl).total_seconds()) <= 43200 or illumination >= 99.2:
        return "🌕", "Pełnia"
    if abs((now_pl - prev_new).total_seconds()) <= 43200 or abs((next_new - now_pl).total_seconds()) <= 43200 or illumination <= 0.8:
        return "🌑", "Nów"

    is_waxing = prev_new > prev_full

    if is_waxing:
        if illumination < 45:
            return "🌒", "Przybywający sierp"
        elif illumination <= 55:
            return "🌓", "Pierwsza kwadra"
        else:
            return "🌔", "Przybywający garb"
    else:
        if illumination > 55:
            return "🌖", "Ubywający garb"
        elif illumination >= 45:
            return "🌗", "Ostatnia kwadra"
        else:
            return "🌘", "Ubywający sierp"

def run_bot():
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_pl = now_utc.astimezone(WARSAW_TZ)

    # Jeśli uruchomienie z harmonogramu (cron), sprawdzamy czy w Polsce jest godzina 19:xx
    if EVENT_NAME == "schedule" and now_pl.hour != TARGET_PL_HOUR:
        print(f"Pomijam wysyłkę — w Polsce jest godz. {now_pl.strftime('%H:%M')} (czekam na {TARGET_PL_HOUR}:00).")
        return

    moon = ephem.Moon(now_utc)
    illumination = moon.phase

    p_new = to_pl(ephem.previous_new_moon(now_utc))
    n_new = to_pl(ephem.next_new_moon(now_utc))
    p_full = to_pl(ephem.previous_full_moon(now_utc))
    n_full = to_pl(ephem.next_full_moon(now_utc))

    p_fq = to_pl(ephem.previous_first_quarter_moon(now_utc))
    n_fq = to_pl(ephem.next_first_quarter_moon(now_utc))
    p_lq = to_pl(ephem.previous_last_quarter_moon(now_utc))
    n_lq = to_pl(ephem.next_last_quarter_moon(now_utc))

    past_events = [
        (p_new, "🌑 Nów"),
        (p_fq, "🌓 Pierwsza kwadra"),
        (p_full, "🌕 Pełnia"),
        (p_lq, "🌗 Ostatnia kwadra"),
    ]
    future_events = [
        (n_new, "🌑 Nów"),
        (n_fq, "🌓 Pierwsza kwadra"),
        (n_full, "🌕 Pełnia"),
        (n_lq, "🌗 Ostatnia kwadra"),
    ]

    last_event_dt, last_event_name = max(past_events, key=lambda x: x[0])
    next_event_dt, next_event_name = min(future_events, key=lambda x: x[0])
    next_update_pl = get_next_scheduled_update(now_pl)

    emoji, phase_name = get_current_phase_info(
        now_pl, illumination, p_new, n_new, p_full, n_full
    )

    message = (
        f"{emoji} *Aktualna faza: {phase_name}*\n"
        f"✨ Oświetlenie tarczy: *{illumination:.1f}%*\n\n"
        f"⏮ *Poprzednia faza:*\n"
        f"{last_event_name} — {format_dt(last_event_dt)}\n\n"
        f"⏭ *Następna faza:*\n"
        f"{next_event_name} — {format_dt(next_event_dt)}\n"
        f"⏳ Odliczanie: *{format_countdown(next_event_dt, now_pl)}*\n\n"
        f"📅 *Najbliższe główne zjawiska:*\n"
        f"• 🌕 Pełnia: {format_dt(n_full)} ({format_countdown(n_full, now_pl)})\n"
        f"• 🌑 Nów: {format_dt(n_new)} ({format_countdown(n_new, now_pl)})\n\n"
        f"🔔 *Następna aktualizacja:*\n"
        f"{format_dt(next_update_pl)} ({format_countdown(next_update_pl, now_pl)})"
    )

    send_telegram_message(message)
    print("Raport księżycowy wysłany pomyślnie według czasu polskiego!")

if __name__ == "__main__":
    run_bot()
