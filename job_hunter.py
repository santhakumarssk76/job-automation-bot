import os
import sys
import csv
import time
import requests
from jobspy import scrape_jobs
from google import genai

# 1. Verify required environment variables upfront
REQUIRED_SECRETS = ["GEMINI_API_KEY", "TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID"]
missing = [k for k in REQUIRED_SECRETS if not os.environ.get(k, "").strip()]
if missing:
    print(f"ERROR: Missing GitHub Secrets: {', '.join(missing)}")
    sys.exit(1)

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"].strip())
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"].strip()
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"].strip()

HISTORY_FILE = "seen_jobs.csv"
PORTFOLIO_URL = "https://santhakumarprotfolio.netlify.app"

# 2. Search Tracks: India (On-site & Remote), Global Remote, and Foreign Visa Sponsorship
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
        with open(HISTORY_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["job_url", "title", "company", "resume_file"])
        return set()
    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        return {row[0] for row in csv.reader(f) if row and row[0] != "job_url"}

def save_seen_url(url, title, company, resume_file):
    with open(HISTORY_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([url, title, company, resume_file])

def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={"chat_id": TELEGRAM_CHAT_ID, "text": text, "disable_web_page_preview": True},
            timeout=15,
        )
        if resp.status_code != 200:
            print(f"Telegram warning ({resp.status_code}): {resp.text}")
    except Exception as e:
        print(f"Telegram request failed: {e}")

def evaluate_job(job, track_info):
    desc = str(job.get("description") or "")[:3500]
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
        res = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        ).text.strip()
        lines = [line.strip() for line in res.splitlines() if line.strip()]
        score_str = "".join(ch for ch in lines[0].replace("SCORE:", "") if ch.isdigit())
        score = int(score_str) if score_str else 0
        resume_choice = lines[1].replace("RESUME:", "").strip() if len(lines) > 1 else "Santha_Kumar_S_Data_Analyst_Resume.pdf"
        tip = lines[2].replace("TIP:", "").strip() if len(lines) > 2 else ""
        return score, resume_choice, tip
    except Exception as e:
        print(f"Gemini evaluation skipped: {e}")
        return 0, "", ""

def main():
    seen_urls = load_seen_urls()
    total_alerts = 0

    for track in SEARCH_TRACKS:
        print(f"--- Scraping: {track['track']} ---")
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
            print(f"Scrape error on {track['track']}: {e}")
            continue

        if jobs is None or jobs.empty:
            print(f"No jobs returned for {track['track']}")
            continue

        print(f"Found {len(jobs)} raw listings for {track['track']}")
        for _, job in jobs.iterrows():
            url = str(job.get("job_url") or "").strip()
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
                total_alerts += 1
                time.sleep(2)

    print(f"Completed run. Total high-match alerts sent: {total_alerts}")

if __name__ == "__main__":
    main()
