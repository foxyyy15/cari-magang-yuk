#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Cari Magang CLI Tool
Membantu mencari lowongan magang (Internship/OJT) di Indonesia dari platform Kalibrr.
Mendukung filter kata kunci, tipe kerja (WFH/Hybrid/Onsite), batas data, serta ekspor ke CSV/JSON.

Author: Antigravity AI Assistant
Date: May 2026
"""

import argparse
import csv
import json
import os
import re
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime

# ANSI Escape Colors untuk Tampilan Premium
COLOR_HEADER = "\033[1;34m"   # Bold Blue
COLOR_TITLE = "\033[1;37m"    # Bold White
COLOR_COMPANY = "\033[36m"    # Cyan
COLOR_LINK = "\033[4;34m"     # Underline Blue
COLOR_BADGE_WFH = "\033[1;32m" # Bold Green
COLOR_BADGE_HYB = "\033[1;33m" # Bold Yellow
COLOR_NUMBER = "\033[1;33m"   # Bold Yellow (numbering)
COLOR_RESET = "\033[0m"       # Reset
COLOR_ERROR = "\033[91m"      # Red
COLOR_SUCCESS = "\033[92m"    # Green
COLOR_WARNING = "\033[93m"    # Yellow

class Spinner:
    """Loading spinner untuk feedback visual saat mengambil data."""
    def __init__(self, message="Mengambil data..."):
        self.message = message
        self.spinner_cycle = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏']
        self.running = False
        self.thread = None

    def _spin(self):
        idx = 0
        while self.running:
            sys.stdout.write(f"\r\033[36m{self.spinner_cycle[idx]}\033[0m {self.message}")
            sys.stdout.flush()
            idx = (idx + 1) % len(self.spinner_cycle)
            time.sleep(0.08)

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._spin)
        self.thread.daemon = True
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join()
        sys.stdout.write("\r" + " " * (len(self.message) + 4) + "\r")
        sys.stdout.flush()

def strip_html(html_str):
    """Membersihkan tag HTML untuk ekspor teks bersih."""
    if not html_str:
        return ""
    clean = re.compile('<.*?>')
    text = re.sub(clean, '', html_str)
    # Merapikan spasi berlebih
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def format_date(date_str):
    """Memformat tanggal ISO menjadi format DD-MM-YYYY."""
    if not date_str:
        return "N/A"
    try:
        dt = date_str.split("T")[0]
        parsed = datetime.strptime(dt, "%Y-%m-%d")
        return parsed.strftime("%d %b %Y")
    except Exception:
        return date_str[:10] if date_str else "N/A"

def format_salary(job):
    """Memformat rentang gaji pekerjaan."""
    salary_shown = job.get("salary_shown", False)
    base = job.get("base_salary")
    maximum = job.get("maximum_salary")
    currency = job.get("salary_currency") or "IDR"
    interval = job.get("salary_interval") or "month"
    
    if salary_shown and (base is not None or maximum is not None):
        try:
            if base is not None and maximum is not None:
                return f"{currency} {int(base):,} - {int(maximum):,}/{interval}"
            elif base is not None:
                return f"{currency} {int(base):,}/{interval}"
            else:
                return f"{currency} {int(maximum):,}/{interval}"
        except Exception:
            return "Visible"
    return "Undisclosed"

def get_job_location(job):
    """Mendapatkan alamat lokasi yang rapi dari data Google Location."""
    loc_comp = job.get("google_location", {}).get("address_components", {}) or {}
    city = loc_comp.get("city")
    region = loc_comp.get("region")
    country = loc_comp.get("country")
    parts = [p for p in [city, region, country] if p]
    return ", ".join(parts) if parts else "Indonesia"

def fetch_jobs(keyword=None, limit=15):
    """Mengambil lowongan magang dari API Kalibrr dengan penanganan paginasi."""
    base_url = "https://www.kalibrr.com/kjs/job_board/search"
    context = ssl._create_unverified_context()
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json"
    }

    all_jobs = []
    offset = 0
    batch_size = 15  # Default batch API Kalibrr

    spinner = Spinner(f"Menghubungi server Kalibrr (Mengambil lowongan magang)...")
    spinner.start()

    try:
        while len(all_jobs) < limit:
            params = {
                "limit": batch_size,
                "offset": offset,
                "country": "Indonesia",
                "work_experience": "100"  # Filter Magang / OJT
            }
            if keyword:
                params["text"] = keyword

            query_str = urllib.parse.urlencode(params)
            url = f"{base_url}?{query_str}"
            req = urllib.request.Request(url, headers=headers)
            
            with urllib.request.urlopen(req, context=context, timeout=15) as response:
                if response.status != 200:
                    break
                data = json.loads(response.read().decode('utf-8'))
                jobs = data.get("jobs", [])
                
                if not jobs:
                    break
                
                all_jobs.extend(jobs)
                total_count = data.get("count", 0)
                
                # Cek jika kita sudah mengambil semua data yang tersedia di server
                if len(all_jobs) >= total_count:
                    break
                    
                # Increment offset untuk halaman berikutnya
                offset += batch_size
                time.sleep(1) # Delay sopan
                
        spinner.stop()
        # Batasi hasil sesuai limit input pengguna
        return all_jobs[:limit]
        
    except Exception as e:
        spinner.stop()
        print(f"\n{COLOR_ERROR}Gagal mengambil data lowongan: {e}{COLOR_RESET}")
        return []

def filter_by_work_type(jobs, wfh_flag, hybrid_flag, onsite_flag):
    """Melakukan filter lokal terhadap tipe pekerjaan (WFH/Hybrid/Onsite)."""
    if not (wfh_flag or hybrid_flag or onsite_flag):
        return jobs  # Tampilkan semua jika tidak ada flag filter khusus

    filtered = []
    for job in jobs:
        is_wfh = job.get("is_work_from_home", False)
        is_hybrid = job.get("is_hybrid", False)
        
        if wfh_flag and is_wfh:
            filtered.append(job)
        elif hybrid_flag and is_hybrid:
            filtered.append(job)
        elif onsite_flag and not is_wfh and not is_hybrid:
            filtered.append(job)
            
    return filtered

def print_jobs_table(jobs):
    """Menampilkan tabel hasil pencarian dengan ANSI color formatting."""
    if not jobs:
        print(f"{COLOR_WARNING}Tidak ada lowongan magang yang cocok dengan kriteria filter.{COLOR_RESET}")
        return
        
    headers = ["No", "Posisi Magang", "Perusahaan", "Lokasi", "Tipe", "Tanggal Rilis"]
    col_widths = [len(h) for h in headers]
    data_rows = []
    
    for idx, job in enumerate(jobs, 1):
        no = str(idx)
        title = job.get("name") or "N/A"
        company = job.get("company_name") or "N/A"
        location = get_job_location(job)
        
        # Tipe kerja
        wfh = "Remote" if job.get("is_work_from_home") else ("Hybrid" if job.get("is_hybrid") else "Onsite")
        
        # Tanggal rilis
        created = format_date(job.get("created_at") or job.get("activation_date"))
        
        row = [no, title, company, location, wfh, created]
        data_rows.append(row)
        
        for i, val in enumerate(row):
            col_widths[i] = max(col_widths[i], len(val))
            
    # Batasi lebar kolom agar tidak berantakan di terminal kecil
    max_widths = [4, 30, 25, 25, 10, 15]
    for i in range(len(col_widths)):
        col_widths[i] = min(col_widths[i], max_widths[i])
        
    # Helper separator line
    def get_sep():
        parts = ["-" * (w + 2) for w in col_widths]
        return "+" + "+".join(parts) + "+"
        
    sep = get_sep()
    print(sep)
    
    # Print Headers
    header_str = "|"
    for i, h in enumerate(headers):
        header_str += f" {COLOR_HEADER}{h.ljust(col_widths[i])}{COLOR_RESET} |"
    print(header_str)
    print(sep)
    
    # Print Rows
    for row in data_rows:
        row_str = "|"
        for i, val in enumerate(row):
            # Truncate if exceeds col width
            if len(val) > col_widths[i]:
                display_val = val[:col_widths[i]-3] + "..."
            else:
                display_val = val.ljust(col_widths[i])
                
            # Pewarnaan khusus
            if i == 0:
                colorized = f"{COLOR_NUMBER}{display_val}{COLOR_RESET}"
            elif i == 1:
                colorized = f"{COLOR_TITLE}{display_val}{COLOR_RESET}"
            elif i == 2:
                colorized = f"{COLOR_COMPANY}{display_val}{COLOR_RESET}"
            elif i == 4:
                if "Remote" in val:
                    colorized = f"{COLOR_BADGE_WFH}{display_val}{COLOR_RESET}"
                elif "Hybrid" in val:
                    colorized = f"{COLOR_BADGE_HYB}{display_val}{COLOR_RESET}"
                else:
                    colorized = f"\033[37m{display_val}{COLOR_RESET}"
            else:
                colorized = display_val
                
            row_str += f" {colorized} |"
        print(row_str)
        
    print(sep)

def print_detailed_links(jobs):
    """Menampilkan tautan pendaftaran magang secara terperinci."""
    print(f"\n{COLOR_HEADER}=== TAUTAN PENDAFTARAN MAGANG (KALIBRR) ==={COLOR_RESET}")
    for idx, job in enumerate(jobs, 1):
        company_code = job.get("company", {}).get("code", "")
        job_id = job.get("id", "")
        slug = job.get("slug", "")
        job_url = f"https://www.kalibrr.com/c/{company_code}/jobs/{job_id}/{slug}"
        
        salary = format_salary(job)
        tenure = job.get("tenure") or "Internship"
        
        print(f"{COLOR_NUMBER}[{idx}]{COLOR_RESET} {COLOR_TITLE}{job.get('name')}{COLOR_RESET} - {COLOR_COMPANY}{job.get('company_name')}{COLOR_RESET}")
        print(f"    Gaji   : {salary} | Tipe: {tenure}")
        print(f"    Link   : {COLOR_LINK}{job_url}{COLOR_RESET}")

def export_data(jobs, format_type, filename):
    """Mengekspor data lowongan magang ke file CSV atau JSON."""
    if not jobs:
        return
        
    sanitized_data = []
    for idx, job in enumerate(jobs, 1):
        company_code = job.get("company", {}).get("code", "")
        job_id = job.get("id", "")
        slug = job.get("slug", "")
        job_url = f"https://www.kalibrr.com/c/{company_code}/jobs/{job_id}/{slug}"
        
        sanitized_data.append({
            "No": idx,
            "Judul Lowongan": job.get("name") or "",
            "Perusahaan": job.get("company_name") or "",
            "Lokasi": get_job_location(job),
            "Remote/WFH": "Ya" if job.get("is_work_from_home") else "Tidak",
            "Hybrid": "Ya" if job.get("is_hybrid") else "Tidak",
            "Tipe Kontrak": job.get("tenure") or "Internship",
            "Gaji": format_salary(job),
            "Tanggal Rilis": format_date(job.get("created_at") or job.get("activation_date")),
            "Link Pendaftaran": job_url,
            "Persyaratan": strip_html(job.get("qualifications") or ""),
            "Deskripsi": strip_html(job.get("description") or "")
        })

    try:
        if format_type.lower() == "csv":
            with open(filename, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=sanitized_data[0].keys())
                writer.writeheader()
                writer.writerows(sanitized_data)
            print(f"\n{COLOR_SUCCESS}Sukses mengekspor {len(jobs)} data ke file CSV: {filename}{COLOR_RESET}")
            
        elif format_type.lower() == "json":
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(sanitized_data, f, indent=4, ensure_ascii=False)
            print(f"\n{COLOR_SUCCESS}Sukses mengekspor {len(jobs)} data ke file JSON: {filename}{COLOR_RESET}")
            
    except Exception as e:
        print(f"\n{COLOR_ERROR}Gagal mengekspor data ke file: {e}{COLOR_RESET}")

def main():
    parser = argparse.ArgumentParser(
        description="Tool Scraping Lowongan Magang Indonesia (Platform Kalibrr) via CLI.",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog="Contoh penggunaan:\n"
               "  python3 cari_magang.py --limit 10\n"
               "  python3 cari_magang.py --keyword \"python\" --wfh\n"
               "  python3 cari_magang.py --keyword \"marketing\" --export csv -o magang_marketing.csv"
    )
    
    parser.add_argument("-k", "--keyword", type=str, help="Kata kunci pencarian magang (contoh: 'data', 'designer')")
    parser.add_argument("-l", "--limit", type=int, default=15, help="Batas jumlah lowongan yang ingin diambil (default: 15)")
    parser.add_argument("--wfh", action="store_true", help="Filter lowongan magang tipe Remote / Work From Home")
    parser.add_argument("--hybrid", action="store_true", help="Filter lowongan magang tipe Hybrid")
    parser.add_argument("--onsite", action="store_true", help="Filter lowongan magang tipe Onsite / WFO")
    parser.add_argument("-e", "--export", type=str, choices=["csv", "json"], help="Ekspor data hasil pencarian ke format: csv atau json")
    parser.add_argument("-o", "--output", type=str, help="Nama file hasil ekspor (default: lowongan_magang.[csv|json])")

    args = parser.parse_args()

    print(f"\n{COLOR_HEADER}====================================================={COLOR_RESET}")
    print(f"{COLOR_HEADER}      Cari Magang CLI - Scraping Tools Kalibrr        {COLOR_RESET}")
    print(f"{COLOR_HEADER}====================================================={COLOR_RESET}")
    
    keyword_display = args.keyword if args.keyword else "Semua Lowongan"
    print(f"Kata Kunci : {COLOR_TITLE}{keyword_display}{COLOR_RESET}")
    print(f"Maksimal   : {COLOR_TITLE}{args.limit} data{COLOR_RESET}")
    
    # Filter Tipe Kerja Log
    filters = []
    if args.wfh: filters.append("Remote/WFH")
    if args.hybrid: filters.append("Hybrid")
    if args.onsite: filters.append("Onsite")
    filter_display = ", ".join(filters) if filters else "Semua Tipe Kerja"
    print(f"Filter Tipe: {COLOR_TITLE}{filter_display}{COLOR_RESET}")
    print("-----------------------------------------------------")

    # Ambil lowongan magang
    # Karena kita melakukan filter lokal (WFH/Hybrid), kita ambil porsi data sedikit lebih banyak dari limit
    # agar hasil yang terfilter lokal tetap mencukupi limit yang diminta pengguna.
    fetch_limit = args.limit
    if args.wfh or args.hybrid or args.onsite:
        fetch_limit = max(args.limit * 3, 50)  # Fetch lebih banyak agar setelah filter lokal tidak kekosongan
        
    jobs = fetch_jobs(args.keyword, limit=fetch_limit)
    
    if not jobs:
        print(f"\n{COLOR_WARNING}Tidak ditemukan lowongan magang untuk kata kunci tersebut.{COLOR_RESET}\n")
        return
        
    # Terapkan filter lokal tipe kerja
    filtered_jobs = filter_by_work_type(jobs, args.wfh, args.hybrid, args.onsite)
    
    # Potong hasil sesuai limit yang diminta user
    filtered_jobs = filtered_jobs[:args.limit]
    
    print(f"\n{COLOR_SUCCESS}Berhasil mendapatkan {len(filtered_jobs)} lowongan magang!{COLOR_RESET}\n")
    
    # Cetak tabel
    print_jobs_table(filtered_jobs)
    
    # Cetak detail links
    print_detailed_links(filtered_jobs)
    
    # Ekspor jika disyaratkan
    if args.export:
        default_filename = f"lowongan_magang.{args.export.lower()}"
        filename = args.output if args.output else default_filename
        export_data(filtered_jobs, args.export, filename)
        
    print(f"\n{COLOR_HEADER}Terima kasih telah menggunakan Cari Magang CLI!{COLOR_RESET}\n")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n{COLOR_WARNING}Program dihentikan oleh pengguna.{COLOR_RESET}\n")
        sys.exit(0)
