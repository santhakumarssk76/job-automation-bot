import os
import csv
import time
import requests
from jobspy import scrape_jobs
import google.generativeai as genai

# 1. Configure Gemini & Telegram from GitHub Secrets
genai.configure(api_key=os.environ["GEMINI_API_KEY"])
model = genai.GenerativeModel("gemini-2.5-flash")
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

HISTORY_FILE = "seen_jobs.csv"
PORTFOLIO_URL = "https://santhakumarprotfolio.netlify.app"

def load_text(filename):
    with open(filename, "r", encoding="utf-8") as f:
        return f.read()

RESUMES = {
    "Santha_Kumar_S_Data_Analyst_Resume.pdf": load_text("resume_analyst.txt"),
    "Santha_Kumar_S_AIML_Engineer_Resume.pdf": load_text("resume_ml.txt"),
    "Santha_Kumar_S_Data_Annotation_Resume.pdf": load_text("resume_annotation.txt"),
}

# 2. Search Tracks: India (Offline & Remote), Global Remote, and Foreign Visa-Sponsored
SEARCH_TRACKS = [
    {
        "track": "🇮🇳 India (Bengaluru On-site & Remote)",
        "sites": ["naukri", "linkedin", "indeed"],
        "term": "Data Analyst OR Business Analyst OR Machine Learning Intern OR AI Engineer",
        "location": "Bengaluru, India",
        "country": "India",
        "remote": False,
        "require_sponsorship": False,
    },
    {
        "track": "🇮🇳 India (Chennai & Hyderabad)",
        "sites": ["naukri", "linkedin", "indeed"],
        "term": "Data Analyst OR Machine Learning OR Data Science Intern",
        "location": "Chennai, India",
        "country": "India",
        "remote": False,
        "require_sponsorship": False,
    },
    {
        "track": "🌍 Global Remote (Work from India)",
        "sites": ["linkedin", "indeed"],
        "term": "Data Analyst OR AI Trainer OR Data Annotation OR Machine Learning",
        "location": "Remote",
        "country": "USA",
        "remote": True,
        "require_sponsorship": False,
    },
    {
        "track": "✈️ Foreign Visa Sponsorship (Germany / UK / EU)",
        "sites": ["linkedin", "indeed", "glassdoor"],
        "term": "Junior Data Analyst OR Junior Machine Learning Engineer visa sponsorship",
        "location": "Germany",
        "country": "Germany",
        "remote": False,
        "require_sponsorship": True,
    },
]

def load_seen_urls():
    if not os.path.exists(HISTORY_FILE):
        return set()
    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        return {row[0] for row in csv.reader(f) if row}

def save_seen_url(url, title, company, resume_file):
    with open(HISTORY_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([url, title, company, resume_file])

def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(
        url,
        json={"chat_id": TELEGRAM_CHAT_ID, "text": text, "disable_web_page_preview": True},
        timeout=15,
    )

def evaluate_job(job, track_info):
    desc = str(job.get("description", ""))[:3500]
    if track_info["require_sponsorship"]:
        keywords = ["visa", "sponsorship", "relocation", "work permit", "blue card"]
        if not any(k in desc.lower() for k in keywords):
            return 0, "", ""

    prompt = f"""
    Evaluate this job posting for Santha Kumar S:
    - Education: Final-year B.Tech in Artificial Intelligence and Data Science (2027, CGPA 8.02)
    - Internships: Machine Learning Intern (Take It Smart), Data Science Intern (White and Box), Deep Learning Intern (Make Vision)
    - Skills: Python, SQL, Tableau, Excel, R, TensorFlow, Keras, Scikit-learn, Pandas, NumPy, Matplotlib, Seaborn, SMOTE
    - Portfolio: {PORTFOLIO_URL}

    Track: {track_info['track']}
    Job Title: {job.get('title')} at {job.get('company')} ({job.get('location')})
    Description: {desc}

    Available Resumes:
    1. Santha_Kumar_S_Data_Analyst_Resume.pdf
    2. Santha_Kumar_S_AIML_Engineer_Resume.pdf
    3. Santha_Kumar_S_Data_Annotation_Resume.pdf

    Rules:
    - Score 1-4 if it requires 2+ years of full-time experience or blocks international/remote applicants.
    - Score 8-10 if suitable for an intern, fresher, junior, or remote contributor role matching his stack.
    - Select the single best resume PDF filename from the 3 options above.

    Reply ONLY in these 3 lines:
    SCORE: <1-10>
    RESUME: <exact pdf filename>
    TIP: <one short sentence on which project/skill or portfolio link to highlight>
    """
    try:
        res = model.generate_content(prompt).text.strip()
        lines = [line.strip() for line in res.splitlines() if line.strip()]
        score = int(lines[0].replace("SCORE:", "").strip())
        resume_choice = lines[1].replace("RESUME:", "").strip()
        tip = lines[2].replace("TIP:", "").strip()
        return score, resume_choice, tip
    except Exception:
        return 0, "", ""

def main():
    seen_urls = load_seen_urls()
    for track in SEARCH_TRACKS:
        try:
            jobs = scrape_jobs(
                site_name=track["sites"],
                search_term=track["term"],
                location=track["location"],
                results_wanted=15,
                hours_old=24,
                country_indeed=track["country"],
                is_remote=track["remote"],
                linkedin_fetch_description=True,
            )
        except Exception as e:
            print(f"Error scraping {track['track']}: {e}")
            continue

        for _, job in jobs.iterrows():
            url = str(job.get("job_url", "")).strip()
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)

            score, resume_file, tip = evaluate_job(job, track)
            if score >= 8:
                save_seen_url(url, job.get("title"), job.get("company"), resume_file)
                msg = (
                    f"{track['track']} | Match: {score}/10\n"
                    f"Role: {job.get('title')}\n"
                    f"Company: {job.get('company')} ({job.get('location')})\n"
                    f"Upload Resume: {resume_file}\n"
                    f"Portfolio Link: {PORTFOLIO_URL}\n"
                    f"Tip: {tip}\n"
                    f"Apply: {url}"
                )
                send_telegram(msg)
                time.sleep(2)

if __name__ == "__main__":
    main()
