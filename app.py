#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Cari Magang Web Server
Backend Flask yang terintegrasi dengan cari_magang.py untuk menyajikan data lowongan magang.

Author: Antigravity AI Assistant
Date: May 2026
"""

from flask import Flask, render_template, request, jsonify
import sys
import os

# Memastikan modul cari_magang dapat di-import
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from cari_magang import (
    fetch_jobs, 
    filter_by_work_type, 
    get_job_location, 
    format_salary, 
    format_date,
    strip_html
)

app = Flask(__name__)

@app.route('/')
def index():
    """Halaman Utama Dashboard Web."""
    return render_template('index.html')

@app.route('/api/search')
def api_search():
    """API Endpoint untuk pencarian lowongan magang."""
    keyword = request.args.get('keyword', None)
    
    # Parsing limit
    try:
        limit = int(request.args.get('limit', 15))
    except ValueError:
        limit = 15
        
    # Parsing filter tipe kerja
    wfh = request.args.get('wfh', 'false').lower() == 'true'
    hybrid = request.args.get('hybrid', 'false').lower() == 'true'
    onsite = request.args.get('onsite', 'false').lower() == 'true'
    
    # Ambil porsi data sedikit lebih banyak jika ada filter tipe kerja lokal
    fetch_limit = limit
    if wfh or hybrid or onsite:
        fetch_limit = max(limit * 3, 50)
        
    jobs = fetch_jobs(keyword, limit=fetch_limit)
    
    if not jobs:
        return jsonify({'count': 0, 'jobs': []})
        
    # Filter tipe kerja lokal
    filtered_jobs = filter_by_work_type(jobs, wfh, hybrid, onsite)
    filtered_jobs = filtered_jobs[:limit]
    
    # Format data pekerjaan agar siap digunakan oleh Frontend
    formatted_jobs = []
    for idx, job in enumerate(filtered_jobs, 1):
        company_info = job.get('company', {}) or {}
        company_code = company_info.get('code', '')
        job_id = job.get('id', '')
        slug = job.get('slug', '')
        job_url = f"https://www.kalibrr.com/c/{company_code}/jobs/{job_id}/{slug}"
        
        formatted_jobs.append({
            "no": idx,
            "id": job_id,
            "title": job.get('name') or 'N/A',
            "company_name": job.get('company_name') or 'N/A',
            "company_logo": company_info.get('logoSmall') or company_info.get('logo_small') or '',
            "location": get_job_location(job),
            "is_work_from_home": job.get('is_work_from_home', False),
            "is_hybrid": job.get('is_hybrid', False),
            "tenure": job.get('tenure') or 'Internship',
            "salary": format_salary(job),
            "date": format_date(job.get('created_at') or job.get('activation_date')),
            "url": job_url,
            # Menyimpan HTML untuk tampilan kaya di modal
            "description": job.get('description') or '',
            "qualifications": job.get('qualifications') or '',
            # Teks bersih untuk ekspor file
            "clean_description": strip_html(job.get('description') or ''),
            "clean_qualifications": strip_html(job.get('qualifications') or '')
        })
        
    return jsonify({
        'count': len(formatted_jobs),
        'jobs': formatted_jobs
    })

if __name__ == '__main__':
    # Berjalan lokal pada port 5000
    app.run(debug=True, host='127.0.0.1', port=5000)
