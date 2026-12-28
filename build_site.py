#!/usr/bin/env python3
"""Builds the NOOR download site (static, GitHub Pages ready).

    python3 site/build_site.py [--apk path/to/app-release.apk]

Reads site/config.json:
  site_url           public URL, e.g. "https://username.github.io/noor-app" (canonical,
                     hreflang, sitemap; leave empty for a local preview)
  github_repo        "owner/repo" whose Releases host the APK; the button then points
                     to releases/latest/download/<apk_name> (a stable URL). If empty,
                     the APK is copied next to the pages (local preview only).
  email_form_action  POST URL of a newsletter form (e.g. Buttondown embed URL). If
                     empty, the email form is not shown (no dead button).
  play_store_url     Google Play listing, e.g.
                     "https://play.google.com/store/apps/details?id=app.noorapp.noor".
                     Leave empty until the app is live on Play. When set, the main
                     button opens Google Play, the APK stays as a secondary link,
                     and /play/ redirects to the listing (a short link to share).
  auto_redirect_android
                     true: Android visitors of the home pages are sent straight to
                     Google Play (once per session; "?apk" in the URL disables it).

Writes site/public/: index.html (Arabic), fr/, en/, privacy/ (from legal/),
play/ (when play_store_url is set), icons, fonts, robots.txt, sitemap.xml (when
site_url is set). No cookie or tracker; the only external request is the
download counter, which reads GitHub's public API.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT.parent
OUT = ROOT / "public"


def esc(s: str) -> str:
    return html.escape(s, quote=True)


# --------------------------------------------------------------------- texts
# Only claims that are true of the current build. No ratings, no store
# availability. The download count is the real figure GitHub reports for the
# release assets, fetched live in the browser (hidden if it cannot be read).
T = {
    "ar": {
        "dir": "rtl",
        "title": "نور — تطبيق الأذان ومواقيت الصلاة والقرآن الكريم والأذكار",
        "description": "نور: تطبيق إسلامي مجاني لأندرويد. أذان تلقائي بأصوات مرخّصة، مواقيت الصلاة والقبلة، "
        "القرآن الكريم بنص موثّق مع التلاوة والتفسير، أذكار الصباح والمساء من حصن المسلم، أدعية، سنن، "
        "سيرة نبوية، تقويم هجري وودجت للصلاة القادمة. بلا حساب وبلا إعلانات، ويعمل دون إنترنت.",
        "tagline": "نورٌ يرافق يومك",
        "lead": "الأذان في وقته، ومواقيت الصلاة لمدينتك، والقرآن الكريم والأذكار والأدعية في تطبيق واحد، "
        "بلا حساب ولا إعلانات، ويعمل دون إنترنت.",
        "download": "تحميل التطبيق لأندرويد",
        "download_meta": "الإصدار {v} · ملف APK · {size}",
        "ios": "نسخة آيفون غير متوفرة بعد.",
        "features_title": "ماذا يقدّم نور؟",
        "features": [
            ("🕌", "أذان تلقائي", "للصلوات الخمس بستة أصوات منها مشاري العفاسي، أذان كامل أو قصير أو نغمة أو صامت، مع تذكير قبل الصلاة وزر لإيقاف الأذان."),
            ("🧭", "مواقيت الصلاة والقبلة", "تُحسب على جهازك حسب مدينتك وطريقة الحساب الرسمية لبلدك، مع بوصلة القبلة والتقويم الهجري."),
            ("📖", "القرآن الكريم", "نص المصحف الموثّق حرفًا بحرف (Tanzil)، مع التلاوة الصوتية والتفسير وترجمات فرنسية وإنجليزية وتركية وأردية وإندونيسية."),
            ("📅", "خطة ختم القرآن", "اختر عدد الأيام، ويرسل لك نور بعد كل صلاة الصفحات التي تقرؤها، مع أسماء الله الحسنى ومسابقة بأسئلة متجددة."),
            ("🤲", "الأذكار والأدعية", "أذكار الصباح والمساء والنوم والاستيقاظ وبعد الصلاة والسفر من حصن المسلم، مع عدّاد."),
            ("🌙", "السنة والحديث والسيرة", "سنن يومية بمصادرها، الأربعون النووية، وفصول من السيرة النبوية تُميّز الروايات المختلف فيها."),
            ("📱", "ودجت وشاشة القفل", "الصلاة القادمة مع العدّ التنازلي والتاريخ الهجري على الشاشة الرئيسية، وعلى شاشة القفل اختياريًا."),
            ("🔔", "تذكيرات تختارها أنت", "آية، سنة، دعاء، أذكار، سيرة… بأوقات وأيام تختارها، مع ساعات هدوء."),
            ("🔒", "خصوصيتك محفوظة", "بلا حساب وبلا إعلانات وبلا تتبّع. بياناتك تبقى على جهازك."),
        ],
        "install_title": "طريقة التثبيت على أندرويد",
        "install_steps": [
            "اضغط على زر التحميل واحفظ الملف NOOR.apk.",
            "افتح الملف من الإشعارات أو من مجلد التنزيلات.",
            "إذا طُلب منك، اسمح بتثبيت التطبيقات من هذا المصدر.",
            "اضغط «تثبيت»، ثم افتح نور واختر مدينتك وفعّل الإشعارات.",
        ],
        "install_note": "قد يعرض أندرويد تحذيرًا لأن التطبيق لا يأتي من متجر Google Play. "
        "يمكنك التحقق من سلامة الملف ببصمة SHA-256 أدناه.",
        "battery_note": "على أجهزة شاومي وأوبو وإنفينكس وغيرها: اجعل نور «غير مقيّد» في إعدادات البطارية وفعّل التشغيل التلقائي ليصل الأذان في وقته.",
        "updates_title": "تابع التحديثات",
        "updates_lead": "اترك بريدك الإلكتروني لتصلك رسالة عند صدور إصدار جديد.",
        "email_label": "البريد الإلكتروني",
        "email_placeholder": "name@example.com",
        "consent": "أوافق على تلقّي رسائل عن تحديثات نور فقط. يمكنني إلغاء الاشتراك في أي وقت.",
        "subscribe": "اشترك",
        "email_privacy": "تُدار القائمة عبر {service}. لا يُستعمل بريدك لأي غرض آخر.",
        "github_watch": "أو تابع الإصدارات على GitHub (Watch ← Custom ← Releases) أو عبر خلاصة RSS.",
        "rss": "خلاصة الإصدارات (RSS)",
        "downloads": "عدد التحميلات: {n}",
        "tags_title": "كلمات البحث",
        "tags": ["أذان", "أذان_العفاسي", "تطبيق_أذان", "مواقيت_الصلاة", "القرآن_الكريم", "تلاوة_القرآن", "تفسير", "أذكار",
                 "أذكار_الصباح", "أذكار_المساء", "حصن_المسلم", "دعاء", "أدعية", "اتجاه_القبلة", "التقويم_الهجري",
                 "رمضان", "السنة_النبوية", "الأربعون_النووية", "السيرة_النبوية", "سبحة_إلكترونية", "تطبيق_إسلامي"],
        "integrity": "بصمة الملف (SHA-256)",
        "sources": "المصادر: نص القرآن من مشروع Tanzil، الأذكار من حصن المسلم، الأحاديث بمراجعها. "
        "أصوات الأذان: عاقب عزيز (CC0)، ومشاري العفاسي وأحمد النفيس ومصطفى أوزجان ومنصور الزهراني عبر AlAdhan (الحقوق لأصحابها).",
        "privacy": "هذه الصفحة لا تستعمل ملفات تعريف الارتباط ولا أدوات تتبّع؛ عدّاد التحميلات يقرأ واجهة GitHub العامة.",
        "privacy_link": "سياسة الخصوصية",
        "play_cta": "حمّله من Google Play",
        "apk_alt": "أو حمّل ملف APK مباشرة",
        "downloads_apk": "تحميلات APK: {n}",
        "play_redirect": "جارٍ فتح صفحة نور على Google Play…",
        "play_manual": "إن لم تُفتح تلقائيًا، اضغط هنا",
        "lang_name": "العربية",
    },
    "fr": {
        "dir": "ltr",
        "title": "NOOR — Application Adhan, heures de prière, Coran, adhkar et douâs",
        "description": "NOOR : application islamique gratuite pour Android. Adhan automatique avec des enregistrements "
        "sous licence, heures de prière et qibla, Coran au texte vérifié avec récitation et tafsir, adhkar du matin "
        "et du soir (Hisn al-Muslim), douâs, sunna, Sîra, calendrier hégirien et widget de la prochaine prière. "
        "Sans compte, sans publicité, fonctionne hors ligne.",
        "tagline": "Une lumière qui accompagne votre journée",
        "lead": "L'adhan à l'heure, les heures de prière de votre ville, le Coran, les adhkar et les douâs "
        "dans une seule application, sans compte ni publicité, et hors ligne.",
        "download": "Télécharger pour Android",
        "download_meta": "Version {v} · fichier APK · {size}",
        "ios": "Pas encore disponible sur iPhone.",
        "features_title": "Ce que propose NOOR",
        "features": [
            ("🕌", "Adhan automatique", "Pour les cinq prières, six voix dont Mishary Alafasy, adhan complet, court, tonalité ou silencieux, rappel avant la prière et bouton pour arrêter l'adhan."),
            ("🧭", "Heures de prière et qibla", "Calculées sur votre téléphone selon votre ville et la méthode officielle de votre pays, avec la boussole de la qibla et le calendrier hégirien."),
            ("📖", "Le Saint Coran", "Texte vérifié lettre par lettre (Tanzil), récitation audio, tafsir et traductions française, anglaise, turque, ourdoue et indonésienne."),
            ("📅", "Plan de khatma", "Choisissez le nombre de jours : après chaque prière, NOOR vous envoie les pages à lire. Avec les 99 Noms d'Allah et un quiz renouvelé."),
            ("🤲", "Adhkar et douâs", "Adhkar du matin, du soir, du coucher, du réveil, après la prière et du voyage, tirés de Hisn al-Muslim, avec compteur."),
            ("🌙", "Sunna, hadith et Sîra", "Des sunnas quotidiennes sourcées, les Quarante hadiths d'an-Nawawi et des chapitres de la Sîra qui signalent les récits discutés."),
            ("📱", "Widget et écran verrouillé", "La prochaine prière, le compte à rebours et la date hégirienne sur l'écran d'accueil, et sur l'écran verrouillé si vous le souhaitez."),
            ("🔔", "Rappels à votre rythme", "Verset, sunna, douâ, adhkar, Sîra… aux heures et aux jours que vous choisissez, avec des heures calmes."),
            ("🔒", "Vie privée respectée", "Sans compte, sans publicité, sans pistage. Vos données restent sur votre téléphone."),
        ],
        "install_title": "Installer sur Android",
        "install_steps": [
            "Touchez le bouton de téléchargement et enregistrez NOOR.apk.",
            "Ouvrez le fichier depuis la notification ou le dossier Téléchargements.",
            "Si Android le demande, autorisez l'installation depuis cette source.",
            "Touchez « Installer », puis ouvrez NOOR, choisissez votre ville et activez les notifications.",
        ],
        "install_note": "Android peut afficher un avertissement car l'application ne vient pas du Google Play Store. "
        "Vous pouvez vérifier l'intégrité du fichier avec l'empreinte SHA-256 ci-dessous.",
        "battery_note": "Sur Xiaomi, OPPO, Infinix et d'autres : mettez NOOR « sans restriction » dans les réglages de batterie et activez le démarrage automatique pour que l'adhan arrive à l'heure.",
        "updates_title": "Suivre les mises à jour",
        "updates_lead": "Laissez votre e-mail pour être prévenu à chaque nouvelle version.",
        "email_label": "Adresse e-mail",
        "email_placeholder": "nom@exemple.com",
        "consent": "J'accepte de recevoir uniquement les annonces de mise à jour de NOOR. Je peux me désabonner à tout moment.",
        "subscribe": "M'abonner",
        "email_privacy": "La liste est gérée par {service}. Votre adresse n'est utilisée à aucune autre fin.",
        "github_watch": "Ou suivez les versions sur GitHub (Watch → Custom → Releases) ou par flux RSS.",
        "rss": "Flux des versions (RSS)",
        "downloads": "Téléchargements : {n}",
        "tags_title": "Recherches associées",
        "tags": ["adhan", "adhan_alafasy", "application_adhan", "heures_de_prière", "horaires_de_prière", "Coran", "Quran", "récitation_du_Coran",
                 "tafsir", "adhkar", "douâ", "dua", "Hisn_al_Muslim", "qibla", "calendrier_hégirien", "Ramadan",
                 "sunna", "hadith", "Sîra", "tasbih", "application_islamique"],
        "integrity": "Empreinte du fichier (SHA-256)",
        "sources": "Sources : texte du Coran du projet Tanzil, adhkar de Hisn al-Muslim, hadiths avec leurs références. "
        "Voix de l'adhan : Aaqib Azeez (CC0), et Mishary Alafasy, Ahmad al-Nafees, Mustafa Özcan et Mansour Al-Zahrani via AlAdhan (droits réservés à leurs auteurs).",
        "privacy": "Cette page n'utilise ni cookies ni outils de pistage ; le compteur de téléchargements lit l'API publique de GitHub.",
        "privacy_link": "Politique de confidentialité",
        "play_cta": "Disponible sur Google Play",
        "apk_alt": "Ou télécharger directement le fichier APK",
        "downloads_apk": "Téléchargements de l'APK : {n}",
        "play_redirect": "Ouverture de NOOR sur Google Play…",
        "play_manual": "Si rien ne s'ouvre, appuyez ici",
        "lang_name": "Français",
    },
    "en": {
        "dir": "ltr",
        "title": "NOOR — Adhan app, prayer times, Quran, adhkar and duas",
        "description": "NOOR: a free Islamic app for Android. Automatic adhan with licensed recordings, prayer times "
        "and qibla, the verified Quran text with recitation and tafsir, morning and evening adhkar (Hisn al-Muslim), "
        "duas, sunnah, Seerah, Hijri calendar and a next-prayer widget. No account, no ads, works offline.",
        "tagline": "A light that walks with your day",
        "lead": "The adhan on time, prayer times for your city, the Quran, adhkar and duas in one app, "
        "with no account, no ads, and offline.",
        "download": "Download for Android",
        "download_meta": "Version {v} · APK file · {size}",
        "ios": "Not available on iPhone yet.",
        "features_title": "What NOOR offers",
        "features": [
            ("🕌", "Automatic adhan", "For the five prayers, six voices including Mishary Alafasy, full or short adhan, tone or silent, a reminder before the prayer, and a Stop button."),
            ("🧭", "Prayer times and qibla", "Calculated on your phone for your city and your country's official method, with a qibla compass and Hijri calendar."),
            ("📖", "The Holy Quran", "The verified text, letter for letter (Tanzil), audio recitation, tafsir, and French, English, Turkish, Urdu and Indonesian translations."),
            ("📅", "Khatma plan", "Pick the number of days: after each prayer, NOOR sends you the pages to read. Plus the 99 Names of Allah and a quiz with fresh questions."),
            ("🤲", "Adhkar and duas", "Morning, evening, bedtime, waking, after-prayer and travel adhkar from Hisn al-Muslim, with a counter."),
            ("🌙", "Sunnah, hadith and Seerah", "Sourced daily sunnahs, an-Nawawi's Forty Hadith, and Seerah chapters that mark disputed reports."),
            ("📱", "Widget and lock screen", "The next prayer, a countdown and the Hijri date on your home screen, and on the lock screen if you like."),
            ("🔔", "Reminders on your schedule", "A verse, sunnah, dua, adhkar, Seerah… at the times and days you choose, with quiet hours."),
            ("🔒", "Your privacy respected", "No account, no ads, no tracking. Your data stays on your phone."),
        ],
        "install_title": "Install on Android",
        "install_steps": [
            "Tap the download button and save NOOR.apk.",
            "Open the file from the notification or your Downloads folder.",
            "If Android asks, allow installing apps from this source.",
            "Tap “Install”, then open NOOR, choose your city and turn on notifications.",
        ],
        "install_note": "Android may show a warning because the app does not come from the Google Play Store. "
        "You can check the file's integrity with the SHA-256 fingerprint below.",
        "battery_note": "On Xiaomi, OPPO, Infinix and others: set NOOR to “unrestricted” in the battery settings and allow autostart so the adhan arrives on time.",
        "updates_title": "Get update news",
        "updates_lead": "Leave your email to hear about each new version.",
        "email_label": "Email address",
        "email_placeholder": "name@example.com",
        "consent": "I agree to receive NOOR update announcements only. I can unsubscribe at any time.",
        "subscribe": "Subscribe",
        "email_privacy": "The list is managed by {service}. Your address is used for nothing else.",
        "github_watch": "Or follow releases on GitHub (Watch → Custom → Releases) or by RSS.",
        "rss": "Releases feed (RSS)",
        "downloads": "Downloads: {n}",
        "tags_title": "Related searches",
        "tags": ["adhan", "alafasy_adhan", "azan_app", "prayer_times", "salah_times", "Quran", "Quran_recitation", "tafsir", "adhkar",
                 "morning_adhkar", "dua", "Hisn_al_Muslim", "qibla", "Hijri_calendar", "Ramadan", "sunnah", "hadith",
                 "Seerah", "tasbih", "Muslim_app", "Islamic_app"],
        "integrity": "File fingerprint (SHA-256)",
        "sources": "Sources: Quran text from the Tanzil Project, adhkar from Hisn al-Muslim, hadith with their references. "
        "Adhan voices: Aaqib Azeez (CC0), and Mishary Alafasy, Ahmad al-Nafees, Mustafa Özcan and Mansour Al-Zahrani via AlAdhan (rights reserved by their reciters).",
        "privacy": "This page uses no cookies and no tracking; the download counter reads GitHub's public API.",
        "privacy_link": "Privacy policy",
        "play_cta": "Get it on Google Play",
        "apk_alt": "Or download the APK file directly",
        "downloads_apk": "APK downloads: {n}",
        "play_redirect": "Opening NOOR on Google Play…",
        "play_manual": "If nothing opens, tap here",
        "lang_name": "English",
    },
}

LANGS = ["ar", "fr", "en"]
PATHS = {"ar": "", "fr": "fr/", "en": "en/"}

CSS = """
@font-face{font-family:Plex;src:url(__ROOT__assets/IBMPlexSansArabic-Regular.ttf) format("truetype");font-weight:400;font-display:swap}
@font-face{font-family:Plex;src:url(__ROOT__assets/IBMPlexSansArabic-Bold.ttf) format("truetype");font-weight:700;font-display:swap}
:root{--green:#0B3D2E;--emerald:#0F7A5A;--gold:#C9A54C;--gold-soft:#E6D3A1;--ivory:#F8F4EA;--ink:#1C2622;--muted:#5b6b64}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;font-family:Plex,system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink);background:var(--ivory);line-height:1.7}
a{color:var(--emerald)}
.wrap{max-width:1040px;margin:0 auto;padding:0 20px}
header.hero{background:linear-gradient(135deg,var(--green),var(--emerald));color:#fff;padding:20px 0 64px;position:relative;overflow:hidden}
header.hero:after{content:"";position:absolute;inset:auto -10% -60px -10%;height:120px;background:var(--ivory);border-radius:50% 50% 0 0}
nav.top{display:flex;justify-content:space-between;align-items:center;gap:12px}
nav.top .brand{display:flex;align-items:center;gap:10px;font-weight:700;font-size:1.2rem;color:#fff;text-decoration:none}
nav.top .brand img{width:40px;height:40px;border-radius:10px}
.langs{display:flex;gap:6px}
.langs a{color:var(--gold-soft);text-decoration:none;padding:4px 10px;border:1px solid rgba(230,211,161,.4);border-radius:999px;font-size:.9rem}
.langs a[aria-current]{background:var(--gold);color:var(--green);border-color:var(--gold)}
.hero-grid{display:grid;grid-template-columns:1.3fr .7fr;gap:32px;align-items:center;margin-top:40px;position:relative;z-index:1}
.hero h1{font-size:clamp(2rem,5vw,3.2rem);margin:0;line-height:1.2}
.hero .tagline{color:var(--gold-soft);font-size:1.2rem;margin:6px 0 16px}
.hero .lead{font-size:1.1rem;opacity:.95;max-width:38em}
.hero-icon{justify-self:center;width:min(240px,60vw);border-radius:28%;box-shadow:0 20px 60px rgba(0,0,0,.35)}
.cta{display:inline-flex;align-items:center;gap:10px;background:var(--gold);color:var(--green);font-weight:700;font-size:1.15rem;padding:14px 26px;border-radius:14px;text-decoration:none;margin-top:18px;box-shadow:0 8px 24px rgba(0,0,0,.25)}
.cta:hover,.cta:focus{background:#d8b65c}
.cta svg{width:24px;height:24px}
.meta{font-size:.9rem;opacity:.85;margin-top:8px}
.count{display:inline-flex;align-items:center;gap:6px;font-weight:600;opacity:1}
.count svg{width:18px;height:18px}
.count[hidden]{display:none}
.alt{display:inline-block;margin-top:10px;color:var(--gold-soft);font-weight:600}
.legal{max-width:760px}.legal h1{color:var(--green)}.legal h2{font-size:1.25rem;margin-top:28px}
section{padding:48px 0}
h2{font-size:1.7rem;margin:0 0 20px;color:var(--green)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:16px}
.card{background:#fff;border-radius:18px;padding:20px;box-shadow:0 2px 10px rgba(11,61,46,.07);border:1px solid #efe8d6}
.card .ico{font-size:1.8rem}
.card h3{margin:6px 0;font-size:1.1rem;color:var(--green)}
.card p{margin:0;color:var(--muted);font-size:.97rem}
ol.steps{padding-inline-start:1.3em}
ol.steps li{margin:6px 0}
.note{background:rgba(201,165,76,.12);border-inline-start:4px solid var(--gold);padding:12px 16px;border-radius:10px;color:var(--ink);margin:12px 0}
.hash{font-family:ui-monospace,monospace;font-size:.85rem;word-break:break-all;direction:ltr;display:block;background:#fff;padding:8px 10px;border-radius:8px;border:1px solid #efe8d6}
form.sub{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-start;margin-top:10px}
form.sub input[type=email]{flex:1 1 260px;padding:12px 14px;font:inherit;border-radius:12px;border:1px solid #cfc5ad;background:#fff;direction:ltr}
form.sub button{padding:12px 22px;font:inherit;font-weight:700;border:0;border-radius:12px;background:var(--emerald);color:#fff;cursor:pointer}
form.sub label.consent{flex-basis:100%;display:flex;gap:8px;font-size:.92rem;color:var(--muted)}
.tags{display:flex;flex-wrap:wrap;gap:8px;list-style:none;padding:0;margin:0}
.tags li{background:#fff;border:1px solid #e3d9bf;border-radius:999px;padding:4px 12px;font-size:.92rem;color:var(--emerald)}
footer{background:var(--green);color:#d9e6df;padding:28px 0;font-size:.9rem}
footer a{color:var(--gold-soft)}
@media (max-width:720px){.hero-grid{grid-template-columns:1fr;text-align:center}.hero-icon{width:150px;grid-row:1}.hero .lead{margin-inline:auto}}
"""

DOWNLOAD_ICON = (
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 3a1 1 0 0 1 1 1v9.59l3.3-3.3a1 1 0 '
    '1 1 1.4 1.42l-5 5a1 1 0 0 1-1.4 0l-5-5a1 1 0 1 1 1.4-1.42L11 13.59V4a1 1 0 0 1 1-1zM5 19h14a1 1 0 1 1 0 2H5a1 '
    '1 0 1 1 0-2z"/></svg>'
)


PLAY_ICON = (
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M5 3.5v17a1 1 0 0 0 1.5.86l14-8.5a1 1 0 0 0 '
    '0-1.72l-14-8.5A1 1 0 0 0 5 3.5z"/></svg>'
)


def md_to_html(md: str) -> str:
    """The small Markdown subset used by legal/*.md: #, ##, "- " lists, paragraphs."""
    out, items, para = [], [], []

    def flush():
        if para:
            out.append(f"<p>{esc(' '.join(para))}</p>")
            para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>")
            items.clear()

    for line in md.splitlines():
        l = line.strip()
        if not l:
            flush()
        elif l.startswith("## "):
            flush(); out.append(f"<h2>{esc(l[3:])}</h2>")
        elif l.startswith("# "):
            flush(); out.append(f"<h1>{esc(l[2:])}</h1>")
        elif l.startswith("- "):
            if para:
                out.append(f"<p>{esc(' '.join(para))}</p>"); para.clear()
            items.append(l[2:])
        else:
            if items:
                flush()
            para.append(l)
    flush()
    return "\n".join(out)


def human_size(n: int) -> str:
    return f"{n / 1_000_000:.1f} MB"


def page(lang: str, cfg: dict, info: dict) -> str:
    t = T[lang]
    root = "../" if PATHS[lang] else ""
    site = cfg["site_url"].rstrip("/")
    url = f"{site}/{PATHS[lang]}" if site else ""
    repo = cfg["github_repo"]
    dl = info["download_url"] if repo else f"{root}{cfg['apk_name']}"
    play = cfg.get("play_store_url", "").strip()
    v = info["version"]
    meta = t["download_meta"].format(v=v, size=info["size"]) if info["size"] else f"{v}"

    alternates = ""
    if site:
        alternates = "".join(
            f'<link rel="alternate" hreflang="{l}" href="{site}/{PATHS[l]}">' for l in LANGS
        ) + f'<link rel="alternate" hreflang="x-default" href="{site}/"><link rel="canonical" href="{url}">'

    ld = {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "name": "NOOR — نور",
        "alternateName": ["نور", "NOOR", "Noor Islamic app"],
        "description": t["description"],
        "operatingSystem": "Android 7.0+",
        "applicationCategory": "LifestyleApplication",
        "inLanguage": LANGS,
        "softwareVersion": v,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"},
        "keywords": ", ".join(x.replace("_", " ") for x in t["tags"]),
    }
    if play:
        ld["installUrl"] = play
        ld["downloadUrl"] = play
    elif repo:
        ld["downloadUrl"] = info["download_url"]
    if info["size"]:
        ld["fileSize"] = info["size"]
    if site:
        ld["url"] = url
        ld["image"] = f"{site}/assets/icon-512.png"

    # Link previews (WhatsApp, Facebook, Telegram, X): absolute HTTPS image
    # with its size, so apps show the large card instead of a thumbnail.
    og_image = (
        f'<meta property="og:image" content="{site}/assets/og.png">'
        f'<meta property="og:image:secure_url" content="{site}/assets/og.png">'
        '<meta property="og:image:type" content="image/png">'
        '<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
        f'<meta property="og:image:alt" content="{esc(t["title"])}">'
        f'<meta name="twitter:image" content="{site}/assets/og.png">'
        if site else ""
    )
    features = "".join(
        f'<div class="card"><div class="ico" aria-hidden="true">{ico}</div><h3>{esc(h)}</h3><p>{esc(p)}</p></div>'
        for ico, h, p in t["features"]
    )
    steps = "".join(f"<li>{esc(s)}</li>" for s in t["install_steps"])
    langs = "".join(
        f'<a href="{root}{PATHS[l]}" hreflang="{l}" lang="{l}"{" aria-current=\"page\"" if l == lang else ""}>{T[l]["lang_name"]}</a>'
        for l in LANGS
    )
    tags = "".join(f"<li>#{esc(x)}</li>" for x in t["tags"])

    email = ""
    if cfg["email_form_action"]:
        email = f"""
      <p>{esc(t['updates_lead'])}</p>
      <form class="sub" action="{esc(cfg['email_form_action'])}" method="post" target="_blank" rel="noopener">
        <label for="email" class="sr">{esc(t['email_label'])}</label>
        <input id="email" type="email" name="email" required autocomplete="email" inputmode="email"
               placeholder="{esc(t['email_placeholder'])}" aria-label="{esc(t['email_label'])}">
        <input type="hidden" name="tag" value="noor-updates">
        <input type="hidden" name="metadata__language" value="{lang}">
        <button type="submit">{esc(t['subscribe'])}</button>
        <label class="consent"><input type="checkbox" required> <span>{esc(t['consent'])}</span></label>
      </form>
      <p class="meta">{esc(t['email_privacy'].format(service=cfg['email_service_name']))}</p>"""
    follow = ""
    if repo:
        follow = (
            f'<p>{esc(t["github_watch"])} '
            f'<a href="https://github.com/{repo}/releases">GitHub</a> · '
            f'<a href="https://github.com/{repo}/releases.atom">{esc(t["rss"])}</a></p>'
        )
    updates = ""
    if email or follow:
        updates = f'<section id="updates"><div class="wrap"><h2>{esc(t["updates_title"])}</h2>{email}{follow}</div></section>'

    integrity = ""
    counter = ""
    if repo:
        # Sum of GitHub's download_count for the APK across every release.
        # Cached for 10 minutes per visitor (the API allows 60 requests/hour/IP).
        counter = (
            f'<p class="meta count" id="dlcount" hidden>{DOWNLOAD_ICON}<span></span></p>\n'
            f'<script>(function(){{var e=document.getElementById("dlcount"),'
            f'tpl={json.dumps(t["downloads_apk" if play else "downloads"], ensure_ascii=False)},k="noor.dl",'
            f'show=function(n){{e.querySelector("span").textContent=tpl.replace("{{n}}",n.toLocaleString("en-US"));e.hidden=false}};'
            f'try{{var c=JSON.parse(sessionStorage.getItem(k)||"null");if(c&&Date.now()-c.t<6e5)return show(c.n)}}catch(_){{}}'
            f'fetch("https://api.github.com/repos/{repo}/releases?per_page=100").then(function(r){{if(!r.ok)throw 0;return r.json()}})'
            f'.then(function(rs){{var n=0;rs.forEach(function(r){{(r.assets||[]).forEach(function(a){{if(a.name==={json.dumps(cfg["apk_name"])})n+=a.download_count}})}});'
            f'try{{sessionStorage.setItem(k,JSON.stringify({{n:n,t:Date.now()}}))}}catch(_){{}}show(n)}}).catch(function(){{}})}})();</script>'
        )
    if info["sha256"]:
        integrity = f'<p><strong>{esc(t["integrity"])}</strong> <code class="hash">{info["sha256"]}</code></p>'

    if play:
        cta = (f'<a class="cta" href="{esc(play)}" rel="noopener">{PLAY_ICON}{esc(t["play_cta"])}</a><br>'
               f'<a class="alt" href="{dl}" download="{cfg["apk_name"]}">{esc(t["apk_alt"])}</a>')
    else:
        cta = f'<a class="cta" href="{dl}" download="{cfg["apk_name"]}">{DOWNLOAD_ICON}{esc(t["download"])}</a>'
    redirect = ""
    if play and cfg.get("auto_redirect_android"):
        redirect = (
            '<script>(function(){try{if(!/Android/i.test(navigator.userAgent)||/[?&]apk\\b/.test(location.search)'
            '||sessionStorage.getItem("noor.play"))return;sessionStorage.setItem("noor.play","1");'
            f'location.replace({json.dumps(play)})}}catch(_){{}}}})();</script>'
        )

    css = CSS.replace("__ROOT__", root)
    return f"""<!DOCTYPE html>
<html lang="{lang}" dir="{t['dir']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(t['title'])}</title>
<meta name="description" content="{esc(t['description'])}">
<meta name="keywords" content="{esc(', '.join(x.replace('_', ' ') for x in t['tags']))}">
<meta name="theme-color" content="#0B3D2E">
{alternates}
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(t['title'])}">
<meta property="og:description" content="{esc(t['lead'])}">
<meta property="og:site_name" content="NOOR · نور">
<meta name="twitter:title" content="{esc(t['title'])}">
<meta name="twitter:description" content="{esc(t['lead'])}">
<meta property="og:locale" content="{ {'ar': 'ar_AR', 'fr': 'fr_FR', 'en': 'en_US'}[lang] }">
{f'<meta property="og:url" content="{url}">' if url else ''}
{og_image}
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" type="image/png" sizes="192x192" href="{root}assets/icon-192.png">
<link rel="apple-touch-icon" href="{root}assets/icon-192.png">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
{redirect}
<style>{css}.sr{{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}}</style>
</head>
<body>
<header class="hero">
  <div class="wrap">
    <nav class="top" aria-label="NOOR">
      <a class="brand" href="{root}{PATHS[lang]}"><img src="{root}assets/icon-192.png" alt="" width="40" height="40">NOOR · نور</a>
      <div class="langs">{langs}</div>
    </nav>
    <div class="hero-grid">
      <div>
        <h1>{esc(t['title'].split(' — ')[0])}</h1>
        <p class="tagline">{esc(t['tagline'])}</p>
        <p class="lead">{esc(t['lead'])}</p>
        {cta}
        <p class="meta">{esc(meta)} · {esc(t['ios'])}</p>
        {counter}
      </div>
      <img class="hero-icon" src="{root}assets/icon-512.png" alt="NOOR" width="240" height="240">
    </div>
  </div>
</header>
<main>
  <section id="features"><div class="wrap"><h2>{esc(t['features_title'])}</h2><div class="grid">{features}</div></div></section>
  <section id="install"><div class="wrap"><h2>{esc(t['install_title'])}</h2>
    <ol class="steps">{steps}</ol>
    <p class="note">{esc(t['install_note'])}</p>
    <p class="note">{esc(t['battery_note'])}</p>
    {integrity}
  </div></section>
  {updates}
  <section id="tags"><div class="wrap"><h2>{esc(t['tags_title'])}</h2><ul class="tags">{tags}</ul></div></section>
</main>
<footer><div class="wrap">
  <p>{esc(t['sources'])}</p>
  <p>{esc(t['privacy'])} · <a href="{root}{PATHS[lang]}privacy/">{esc(t['privacy_link'])}</a></p>
  <p>© NOOR · نور</p>
</div></footer>
</body>
</html>
"""


def simple_page(lang: str, cfg: dict, title: str, body: str, depth: int, path: str) -> str:
    t = T[lang]
    root = "../" * depth
    site = cfg["site_url"].rstrip("/")
    canonical = f'<link rel="canonical" href="{site}/{path}">' if site else ""
    css = CSS.replace("__ROOT__", root)
    return f"""<!DOCTYPE html>
<html lang="{lang}" dir="{t['dir']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} — NOOR · نور</title>
{canonical}
<meta name="theme-color" content="#0B3D2E">
<link rel="icon" type="image/png" sizes="192x192" href="{root}assets/icon-192.png">
<style>{css}</style>
</head>
<body>
<header class="hero" style="padding:20px 0 72px"><div class="wrap">
  <nav class="top" aria-label="NOOR"><a class="brand" href="{root}{PATHS[lang]}"><img src="{root}assets/icon-192.png" alt="" width="40" height="40">NOOR · نور</a></nav>
</div></header>
<main><section><div class="wrap legal">{body}</div></section></main>
<footer><div class="wrap"><p>© NOOR · نور</p></div></footer>
</body>
</html>
"""


def play_redirect_page(cfg: dict, play: str) -> str:
    t = T["ar"]
    links = " · ".join(f'<a href="{esc(play)}" lang="{l}">{esc(T[l]["play_manual"])}</a>' for l in LANGS)
    msg = " / ".join(esc(T[l]["play_redirect"]) for l in LANGS)
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>NOOR · نور — Google Play</title>
<meta name="robots" content="noindex">
<meta http-equiv="refresh" content="0; url={esc(play)}">
<link rel="canonical" href="{esc(play)}">
<script>location.replace({json.dumps(play)});</script>
<style>body{{font-family:system-ui,sans-serif;background:#0B3D2E;color:#fff;display:grid;place-items:center;min-height:100vh;margin:0;text-align:center;padding:20px}}a{{color:#E6D3A1}}</style>
</head>
<body><div><p>{msg}</p><p>{links}</p></div></body>
</html>
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apk", default=str(APP / "build/app/outputs/flutter-apk/app-release.apk"))
    args = ap.parse_args()
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    repo = cfg.get("github_repo", "").strip()
    if repo and not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        print(f"config.json: github_repo must be 'owner/repo', got {repo!r}", file=sys.stderr)
        return 1

    pub = APP / "pubspec.yaml"
    m = re.search(r"^version:\s*([\w.]+)", pub.read_text(encoding="utf-8"), re.M) if pub.exists() else None
    version = m.group(1) if m else cfg.get("version", "")

    apk = Path(args.apk)
    size, sha = "", ""
    if apk.exists():
        data = apk.read_bytes()
        size, sha = human_size(len(data)), hashlib.sha256(data).hexdigest()
    elif not repo:
        print(f"APK not found at {apk}: build it or set github_repo.", file=sys.stderr)
        return 1
    else:
        meta = ROOT / "release.json"  # written by tools/publish_release.sh when building without the APK
        if meta.exists():
            j = json.loads(meta.read_text(encoding="utf-8"))
            size, sha, version = j.get("size", ""), j.get("sha256", ""), j.get("version", version)

    info = {
        "version": version,
        "size": size,
        "sha256": sha,
        "download_url": f"https://github.com/{repo}/releases/latest/download/{cfg['apk_name']}" if repo else "",
    }

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "assets").mkdir(parents=True)
    for f in ("IBMPlexSansArabic-Regular.ttf", "IBMPlexSansArabic-Bold.ttf", "OFL-IBMPlexSansArabic.txt"):
        src = ROOT / "assets" / f
        if not src.exists():
            src = APP / "assets/fonts" / f
        shutil.copy(src, OUT / "assets" / f)
    icon_src = ROOT / "assets/icon-512.png"
    if icon_src.exists():
        for f in ("icon-512.png", "icon-192.png", "og.png"):
            shutil.copy(ROOT / "assets" / f, OUT / "assets" / f)
    else:
        from PIL import Image  # only needed inside the app repository

        icon = Image.open(APP / "assets/images/app_icon.png").convert("RGBA")
        icon.resize((512, 512), Image.LANCZOS).save(OUT / "assets/icon-512.png", optimize=True)
        icon.resize((192, 192), Image.LANCZOS).save(OUT / "assets/icon-192.png", optimize=True)
        og = Image.new("RGB", (1200, 630), (11, 61, 46))
        og.paste(icon.resize((420, 420), Image.LANCZOS), (390, 105), icon.resize((420, 420), Image.LANCZOS))
        og.save(OUT / "assets/og.png", optimize=True)

    for lang in LANGS:
        d = OUT / PATHS[lang]
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(page(lang, cfg, info), encoding="utf-8")

    for lang in LANGS:
        src = ROOT / "legal" / f"privacy_{lang}.md"
        if not src.exists():
            src = APP / "assets/legal" / f"privacy_{lang}.md"
        d = OUT / PATHS[lang] / "privacy"
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(simple_page(lang, cfg, T[lang]["privacy_link"],
                                                  md_to_html(src.read_text(encoding="utf-8")),
                                                  depth=2 if PATHS[lang] else 1, path=f"{PATHS[lang]}privacy/"),
                                      encoding="utf-8")

    play = cfg.get("play_store_url", "").strip()
    if play:
        (OUT / "play").mkdir()
        (OUT / "play/index.html").write_text(play_redirect_page(cfg, play), encoding="utf-8")

    if not repo:
        shutil.copy(apk, OUT / cfg["apk_name"])

    site = cfg["site_url"].rstrip("/")
    robots = "User-agent: *\nAllow: /\n" + (f"Sitemap: {site}/sitemap.xml\n" if site else "")
    (OUT / "robots.txt").write_text(robots, encoding="utf-8")
    if site:
        urls = "".join(
            f"<url><loc>{site}/{PATHS[l]}</loc>"
            + "".join(f'<xhtml:link rel="alternate" hreflang="{a}" href="{site}/{PATHS[a]}"/>' for a in LANGS)
            + "</url>"
            for l in LANGS
        ) + "".join(f"<url><loc>{site}/{PATHS[l]}privacy/</loc></url>" for l in LANGS)
        (OUT / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            f'xmlns:xhtml="http://www.w3.org/1999/xhtml">{urls}</urlset>\n',
            encoding="utf-8",
        )
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Built {OUT} · version {version} · {size or 'size unknown'} · "
          f"download: {info['download_url'] or 'local ' + cfg['apk_name']} · "
          f"email form: {'on' if cfg['email_form_action'] else 'off'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
