"""Prescription analysis helpers for Roshtaty.

The modules in this package answer one question each and never write to the
medicine database:

    normalize     text folding, dose and dosage-form noise stripping
    fuzzy_match   garbled OCR line -> closest real medicine in the database
    line_filter   which OCR lines are medicine lines at all
    interactions  label-derived conflict checks between picked medicines
    substitution  review-only alternatives for a conflicting medicine
    pipeline      runs the steps above in order and shapes the API response

Nothing here imports the OCR, parser or model code, and nothing here changes
them. Interaction output is label text for review, not prescribing advice.
"""
