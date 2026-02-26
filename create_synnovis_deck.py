#!/usr/bin/env python3
"""Create the Synnovis Cyber Incident presentation via Google Slides API."""
import sys
import pathlib

SCRIPTS = pathlib.Path(__file__).parent / "skills" / "google-slides-hitl-mcp" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from google_auth import get_user_credentials
from slides_api import SlidesClient
from api_retry import with_retry

creds = get_user_credentials()
client = SlidesClient(creds)
pres_id = client.create_presentation("Synnovis Cyber Incident: A GRC Analysis")
print(f"Presentation ID: {pres_id}")
svc = client.slides_service

# Get default slide to delete
pres = svc.presentations().get(presentationId=pres_id).execute()
default_slide_id = pres["slides"][0]["objectId"]

# Color palette (dark academic theme)
DARK_BG = {"red": 0.11, "green": 0.12, "blue": 0.14}
ACCENT_RED = {"red": 0.82, "green": 0.18, "blue": 0.18}
ACCENT_BLUE = {"red": 0.20, "green": 0.47, "blue": 0.84}
ACCENT_GOLD = {"red": 0.93, "green": 0.76, "blue": 0.26}
WHITE = {"red": 1.0, "green": 1.0, "blue": 1.0}
LIGHT_GRAY = {"red": 0.78, "green": 0.80, "blue": 0.82}
MED_GRAY = {"red": 0.35, "green": 0.37, "blue": 0.40}
CARD_BG = {"red": 0.16, "green": 0.17, "blue": 0.20}

EMU = 914400


def emu(inches):
    return int(inches * EMU)


def text_box(slide_id, obj_id, x, y, w, h, text, font_size=14,
             bold=False, color=None, align="START", font="Montserrat"):
    if color is None:
        color = WHITE
    return [
        {"createShape": {
            "objectId": obj_id,
            "shapeType": "TEXT_BOX",
            "elementProperties": {
                "pageObjectId": slide_id,
                "size": {"width": {"magnitude": emu(w), "unit": "EMU"},
                         "height": {"magnitude": emu(h), "unit": "EMU"}},
                "transform": {"scaleX": 1, "scaleY": 1,
                              "translateX": emu(x), "translateY": emu(y),
                              "unit": "EMU"},
            }
        }},
        {"insertText": {"objectId": obj_id, "text": text, "insertionIndex": 0}},
        {"updateTextStyle": {
            "objectId": obj_id,
            "style": {
                "fontFamily": font,
                "fontSize": {"magnitude": font_size, "unit": "PT"},
                "foregroundColor": {"opaqueColor": {"rgbColor": color}},
                "bold": bold,
            },
            "textRange": {"type": "ALL"},
            "fields": "fontFamily,fontSize,foregroundColor,bold",
        }},
        {"updateParagraphStyle": {
            "objectId": obj_id,
            "style": {"alignment": align},
            "textRange": {"type": "ALL"},
            "fields": "alignment",
        }},
    ]


def bg(slide_id, color):
    return {"updatePageProperties": {
        "objectId": slide_id,
        "pageProperties": {
            "pageBackgroundFill": {
                "solidFill": {"color": {"rgbColor": color}}
            }
        },
        "fields": "pageBackgroundFill",
    }}


def rect(slide_id, obj_id, x, y, w, h, color):
    return {"createShape": {
        "objectId": obj_id,
        "shapeType": "RECTANGLE",
        "elementProperties": {
            "pageObjectId": slide_id,
            "size": {"width": {"magnitude": emu(w), "unit": "EMU"},
                     "height": {"magnitude": emu(h), "unit": "EMU"}},
            "transform": {"scaleX": 1, "scaleY": 1,
                          "translateX": emu(x), "translateY": emu(y),
                          "unit": "EMU"},
        }
    }}


def fill_shape(obj_id, color):
    return {"updateShapeProperties": {
        "objectId": obj_id,
        "shapeProperties": {
            "shapeBackgroundFill": {
                "solidFill": {"color": {"rgbColor": color}}
            },
            "outline": {
                "propertyState": "NOT_RENDERED",
            },
        },
        "fields": "shapeBackgroundFill,outline",
    }}


all_requests = []

# Delete default slide
all_requests.append({"deleteObject": {"objectId": default_slide_id}})

# ================================================================
# SLIDE 1: Title
# ================================================================
s1 = "slide_01"
all_requests.append({"createSlide": {
    "objectId": s1,
    "slideLayoutReference": {"predefinedLayout": "BLANK"},
}})
all_requests.append(bg(s1, DARK_BG))
all_requests.append(rect(s1, "s1_bar", 0, 0, 10, 0.08, ACCENT_RED))
all_requests.append(fill_shape("s1_bar", ACCENT_RED))
all_requests.extend(text_box(s1, "s1_title", 0.8, 1.2, 8.4, 1.2,
    "The Synnovis Cyber Incident",
    font_size=36, bold=True, color=WHITE, align="CENTER"))
all_requests.extend(text_box(s1, "s1_sub", 1.5, 2.5, 7.0, 0.8,
    "A Master\u2019s-Level Analysis of Governance, Regulation,\n"
    "and Compliance Failures in NHS Healthcare",
    font_size=16, color=LIGHT_GRAY, align="CENTER"))
all_requests.extend(text_box(s1, "s1_meta", 2.5, 3.6, 5.0, 0.5,
    "Qilin Ransomware Group  |  June 3, 2024  |  400GB Data Exfiltrated",
    font_size=11, color=ACCENT_GOLD, align="CENTER"))
all_requests.append(rect(s1, "s1_bbar", 0, 5.35, 10, 0.08, ACCENT_BLUE))
all_requests.append(fill_shape("s1_bbar", ACCENT_BLUE))
all_requests.extend(text_box(s1, "s1_acad", 3.0, 4.4, 4.0, 0.4,
    "Graduate Seminar in Cybersecurity GRC",
    font_size=10, color=MED_GRAY, align="CENTER"))

# ================================================================
# SLIDE 2: Executive Summary
# ================================================================
s2 = "slide_02"
all_requests.append({"createSlide": {
    "objectId": s2,
    "slideLayoutReference": {"predefinedLayout": "BLANK"},
}})
all_requests.append(bg(s2, DARK_BG))
all_requests.append(rect(s2, "s2_bar", 0, 0, 10, 0.06, ACCENT_RED))
all_requests.append(fill_shape("s2_bar", ACCENT_RED))
all_requests.extend(text_box(s2, "s2_title", 0.6, 0.25, 8.8, 0.5,
    "Executive Summary", font_size=28, bold=True, color=WHITE))
all_requests.append(rect(s2, "s2_line", 0.6, 0.85, 1.5, 0.04, ACCENT_RED))
all_requests.append(fill_shape("s2_line", ACCENT_RED))
all_requests.extend(text_box(s2, "s2_body", 0.6, 1.1, 8.8, 3.8,
    "On June 3, 2024, Synnovis \u2014 a critical pathology services provider for "
    "NHS trusts in South-East London \u2014 suffered a devastating ransomware "
    "attack by the Qilin group.\n\n"
    "\u2022  11,000+ outpatient appointments cancelled\n"
    "\u2022  1,500+ operations postponed, including cancer treatments\n"
    "\u2022  400GB of sensitive patient data exfiltrated and leaked on the dark web\n"
    "\u2022  6-month recovery period (services restored December 2024)\n"
    "\u2022  Estimated cost: \u00a332.7\u2013\u00a337.7 million\n"
    "\u2022  One patient death partially attributed to care delays\n\n"
    "Root cause: Compromised credentials exploited due to absent Multi-Factor "
    "Authentication (MFA). The incident exposed systemic GRC failures across "
    "access control, vendor risk management, data protection, and disaster recovery.",
    font_size=13, color=LIGHT_GRAY))

# ================================================================
# SLIDE 3: Incident Timeline
# ================================================================
s3 = "slide_03"
all_requests.append({"createSlide": {
    "objectId": s3,
    "slideLayoutReference": {"predefinedLayout": "BLANK"},
}})
all_requests.append(bg(s3, DARK_BG))
all_requests.append(rect(s3, "s3_bar", 0, 0, 10, 0.06, ACCENT_RED))
all_requests.append(fill_shape("s3_bar", ACCENT_RED))
all_requests.extend(text_box(s3, "s3_title", 0.6, 0.25, 8.8, 0.5,
    "Incident Timeline: From Breach to Recovery",
    font_size=28, bold=True, color=WHITE))
all_requests.append(rect(s3, "s3_line", 0.6, 0.85, 2.0, 0.04, ACCENT_RED))
all_requests.append(fill_shape("s3_line", ACCENT_RED))

timeline = [
    ("June 3, 2024", "Qilin ransomware infiltrates\nSynnovis IT systems; critical\npathology services disrupted", ACCENT_RED),
    ("June 4, 2024", "NHS England declares Critical\nIncident; emergency patients\ndiverted across London", ACCENT_RED),
    ("June 10, 2024", "National appeal for O-type\nblood donors due to inability\nto match blood types", ACCENT_GOLD),
    ("June 20, 2024", "Qilin leaks 400GB patient\ndata on dark web; injunction\nobtained against publication", ACCENT_RED),
    ("Dec 2024", "Services fully restored after\n6-month recovery effort and\ncomplete IT infrastructure rebuild", ACCENT_BLUE),
    ("Jan 2025", "Financial impact estimated at\n\u00a332.7\u2013\u00a337.7 million; exceeds\nSynnovis 2023 annual profits", ACCENT_GOLD),
    ("Jun 2025", "Patient death partially linked\nto cyberattack-caused delays\nin medical care delivery", ACCENT_RED),
    ("Nov 2025", "Forensic review completed;\nimpacted organizations notified\nof data breach (18 months later)", ACCENT_BLUE),
]
for i, (date, desc, color) in enumerate(timeline):
    col = i % 4
    row = i // 4
    x = 0.4 + col * 2.35
    y = 1.15 + row * 2.1
    all_requests.extend(text_box(s3, f"s3_d{i}", x, y, 2.1, 0.35,
        date, font_size=11, bold=True, color=color))
    all_requests.extend(text_box(s3, f"s3_t{i}", x, y + 0.35, 2.1, 1.2,
        desc, font_size=9, color=LIGHT_GRAY))

# ================================================================
# SLIDE 4: GRC Control Failures
# ================================================================
s4 = "slide_04"
all_requests.append({"createSlide": {
    "objectId": s4,
    "slideLayoutReference": {"predefinedLayout": "BLANK"},
}})
all_requests.append(bg(s4, DARK_BG))
all_requests.append(rect(s4, "s4_bar", 0, 0, 10, 0.06, ACCENT_RED))
all_requests.append(fill_shape("s4_bar", ACCENT_RED))
all_requests.extend(text_box(s4, "s4_title", 0.6, 0.25, 8.8, 0.5,
    "Root Cause: GRC Control Failures (CIS Controls v8)",
    font_size=26, bold=True, color=WHITE))
all_requests.append(rect(s4, "s4_line", 0.6, 0.85, 2.5, 0.04, ACCENT_RED))
all_requests.append(fill_shape("s4_line", ACCENT_RED))

controls = [
    ("CIS 6: Access\nControl", "No MFA on remote access\nor admin accounts.\nStolen credentials used\nwithout verification.\nSafeguards 6.3, 6.5 failed.", ACCENT_RED),
    ("CIS 15: Vendor\nManagement", "NHS failed to audit\nSynnovis security controls.\nSupplier vulnerabilities\nbecame NHS vulnerabilities.\nSafeguard 15.1 failed.", ACCENT_GOLD),
    ("CIS 11: Data\nRecovery", "No immutable backups.\n6-month recovery period.\nNo isolated recovery\nenvironments available.\nSafeguard 11.1 failed.", ACCENT_BLUE),
    ("CIS 4: Data\nProtection", "400GB exfiltrated.\nInadequate encryption\nat rest. No DLP measures\nto detect mass exfil.\nSafeguard 4.1 failed.", ACCENT_RED),
]
for i, (title, desc, color) in enumerate(controls):
    x = 0.4 + i * 2.35
    card_id = f"s4_card{i}"
    all_requests.append(rect(s4, card_id, x, 1.1, 2.1, 3.2, CARD_BG))
    all_requests.append(fill_shape(card_id, CARD_BG))
    bar_id = f"s4_cbar{i}"
    all_requests.append(rect(s4, bar_id, x, 1.1, 2.1, 0.06, color))
    all_requests.append(fill_shape(bar_id, color))
    all_requests.extend(text_box(s4, f"s4_ct{i}", x + 0.15, 1.3, 1.8, 0.6,
        title, font_size=12, bold=True, color=color))
    all_requests.extend(text_box(s4, f"s4_cd{i}", x + 0.15, 1.95, 1.8, 2.1,
        desc, font_size=10, color=LIGHT_GRAY))

all_requests.extend(text_box(s4, "s4_note", 0.6, 4.5, 8.8, 0.5,
    "Attack vector: Compromised credentials (phishing) \u2192 No MFA \u2192 "
    "Lateral movement \u2192 Encryption + Exfiltration",
    font_size=10, color=MED_GRAY, align="CENTER"))

# ================================================================
# SLIDE 5: Regulatory & Compliance Implications
# ================================================================
s5 = "slide_05"
all_requests.append({"createSlide": {
    "objectId": s5,
    "slideLayoutReference": {"predefinedLayout": "BLANK"},
}})
all_requests.append(bg(s5, DARK_BG))
all_requests.append(rect(s5, "s5_bar", 0, 0, 10, 0.06, ACCENT_RED))
all_requests.append(fill_shape("s5_bar", ACCENT_RED))
all_requests.extend(text_box(s5, "s5_title", 0.6, 0.25, 8.8, 0.5,
    "Regulatory & Compliance Implications",
    font_size=28, bold=True, color=WHITE))
all_requests.append(rect(s5, "s5_line", 0.6, 0.85, 2.0, 0.04, ACCENT_RED))
all_requests.append(fill_shape("s5_line", ACCENT_RED))

# GDPR card
all_requests.append(rect(s5, "s5_gdpr_bg", 0.5, 1.15, 4.3, 3.5, CARD_BG))
all_requests.append(fill_shape("s5_gdpr_bg", CARD_BG))
all_requests.append(rect(s5, "s5_gdpr_bar", 0.5, 1.15, 4.3, 0.06, ACCENT_RED))
all_requests.append(fill_shape("s5_gdpr_bar", ACCENT_RED))
all_requests.extend(text_box(s5, "s5_gdpr_t", 0.7, 1.35, 3.9, 0.4,
    "GDPR Exposure", font_size=16, bold=True, color=ACCENT_RED))
all_requests.extend(text_box(s5, "s5_gdpr_b", 0.7, 1.85, 3.9, 2.5,
    "\u2022  Potential fines: up to 4% of annual global\n"
    "   turnover or \u20ac20M (whichever is higher)\n\n"
    "\u2022  ICO investigation expected to set precedent\n"
    "   for healthcare supply chain accountability\n\n"
    "\u2022  Breach of data security, integrity, and\n"
    "   availability principles (Articles 5, 32)\n\n"
    "\u2022  18-month delay in breach notification\n"
    "   raises additional compliance concerns",
    font_size=11, color=LIGHT_GRAY))

# Legal card
all_requests.append(rect(s5, "s5_legal_bg", 5.2, 1.15, 4.3, 3.5, CARD_BG))
all_requests.append(fill_shape("s5_legal_bg", CARD_BG))
all_requests.append(rect(s5, "s5_legal_bar", 5.2, 1.15, 4.3, 0.06, ACCENT_GOLD))
all_requests.append(fill_shape("s5_legal_bar", ACCENT_GOLD))
all_requests.extend(text_box(s5, "s5_legal_t", 5.4, 1.35, 3.9, 0.4,
    "Legal & Litigation Risk", font_size=16, bold=True, color=ACCENT_GOLD))
all_requests.extend(text_box(s5, "s5_legal_b", 5.4, 1.85, 3.9, 2.5,
    "\u2022  Class-action lawsuits from affected patients\n"
    "   for data exposure and care delays\n\n"
    "\u2022  Injunction obtained to prevent further\n"
    "   publication of stolen data (Sept 2024)\n\n"
    "\u2022  Contractual liability questions between\n"
    "   NHS trusts and Synnovis (SLA breaches)\n\n"
    "\u2022  Potential criminal negligence inquiry\n"
    "   following patient death attribution",
    font_size=11, color=LIGHT_GRAY))

# ================================================================
# SLIDE 6: Business Impact Analysis
# ================================================================
s6 = "slide_06"
all_requests.append({"createSlide": {
    "objectId": s6,
    "slideLayoutReference": {"predefinedLayout": "BLANK"},
}})
all_requests.append(bg(s6, DARK_BG))
all_requests.append(rect(s6, "s6_bar", 0, 0, 10, 0.06, ACCENT_RED))
all_requests.append(fill_shape("s6_bar", ACCENT_RED))
all_requests.extend(text_box(s6, "s6_title", 0.6, 0.25, 8.8, 0.5,
    "Business Impact Analysis: Four Dimensions of Harm",
    font_size=26, bold=True, color=WHITE))
all_requests.append(rect(s6, "s6_line", 0.6, 0.85, 2.5, 0.04, ACCENT_RED))
all_requests.append(fill_shape("s6_line", ACCENT_RED))

impacts = [
    ("\u00a332.7\u2013\u00a337.7M", "Financial",
     "Incident response, forensics,\nsystem rebuild, legal fees,\nlost revenue. Exceeded\n2023 annual profits.", ACCENT_RED),
    ("400 GB", "Data Breach",
     "Sensitive patient data\nexfiltrated and published.\nPII, medical records,\nblood test results.", ACCENT_GOLD),
    ("11,000+", "Operations",
     "Appointments cancelled.\n1,500+ surgeries delayed.\nCancer treatments postponed.\nBlood matching disrupted.", ACCENT_BLUE),
    ("1 Death", "Patient Safety",
     "Patient death partially\nattributed to care delays.\nDemonstrates cyber risk\nas patient safety risk.", ACCENT_RED),
]
for i, (stat, label, desc, color) in enumerate(impacts):
    x = 0.4 + i * 2.35
    card_id = f"s6_card{i}"
    all_requests.append(rect(s6, card_id, x, 1.1, 2.1, 3.5, CARD_BG))
    all_requests.append(fill_shape(card_id, CARD_BG))
    bar_id = f"s6_cbar{i}"
    all_requests.append(rect(s6, bar_id, x, 1.1, 2.1, 0.06, color))
    all_requests.append(fill_shape(bar_id, color))
    all_requests.extend(text_box(s6, f"s6_stat{i}", x + 0.15, 1.3, 1.8, 0.55,
        stat, font_size=22, bold=True, color=color, align="CENTER"))
    all_requests.extend(text_box(s6, f"s6_lab{i}", x + 0.15, 1.85, 1.8, 0.35,
        label, font_size=13, bold=True, color=WHITE, align="CENTER"))
    all_requests.extend(text_box(s6, f"s6_desc{i}", x + 0.15, 2.3, 1.8, 2.0,
        desc, font_size=10, color=LIGHT_GRAY, align="CENTER"))

# ================================================================
# SLIDE 7: Corrective Action Plan
# ================================================================
s7 = "slide_07"
all_requests.append({"createSlide": {
    "objectId": s7,
    "slideLayoutReference": {"predefinedLayout": "BLANK"},
}})
all_requests.append(bg(s7, DARK_BG))
all_requests.append(rect(s7, "s7_bar", 0, 0, 10, 0.06, ACCENT_BLUE))
all_requests.append(fill_shape("s7_bar", ACCENT_BLUE))
all_requests.extend(text_box(s7, "s7_title", 0.6, 0.25, 8.8, 0.5,
    "Corrective Action Plan: Four Strategic Initiatives",
    font_size=26, bold=True, color=WHITE))
all_requests.append(rect(s7, "s7_line", 0.6, 0.85, 2.5, 0.04, ACCENT_BLUE))
all_requests.append(fill_shape("s7_line", ACCENT_BLUE))

actions = [
    ("01", "FIDO2 MFA\nEnforcement",
     "Implement phishing-resistant\nFIDO2-compliant MFA across\nall remote access, admin\naccounts, VPN, and cloud\nservices. Embed strong\nauthentication as culture.",
     ACCENT_RED),
    ("02", "Vendor Risk\nManagement",
     "Mandatory annual security\naudits and penetration\ntesting for all critical\nsuppliers. Contractual\nincident notification and\naccountability clauses.",
     ACCENT_GOLD),
    ("03", "Zero Trust\nArchitecture",
     "Phased ZTA implementation:\nverify every user/device,\nleast-privilege access,\ncontinuous monitoring.\nEliminate implicit trust\nacross network boundaries.",
     ACCENT_BLUE),
    ("04", "Immutable Backups\n& DR",
     "Immutable backup strategy\nfor all critical systems.\nIsolated recovery environments.\nRegular DR testing with\nclear communication\nprotocols and RTOs.",
     ACCENT_GOLD),
]
for i, (num, title, desc, color) in enumerate(actions):
    x = 0.4 + i * 2.35
    card_id = f"s7_card{i}"
    all_requests.append(rect(s7, card_id, x, 1.1, 2.1, 3.7, CARD_BG))
    all_requests.append(fill_shape(card_id, CARD_BG))
    bar_id = f"s7_cbar{i}"
    all_requests.append(rect(s7, bar_id, x, 1.1, 2.1, 0.06, color))
    all_requests.append(fill_shape(bar_id, color))
    all_requests.extend(text_box(s7, f"s7_num{i}", x + 0.15, 1.25, 1.8, 0.45,
        num, font_size=28, bold=True, color=color, align="CENTER"))
    all_requests.extend(text_box(s7, f"s7_at{i}", x + 0.15, 1.7, 1.8, 0.55,
        title, font_size=12, bold=True, color=WHITE, align="CENTER"))
    all_requests.extend(text_box(s7, f"s7_ad{i}", x + 0.15, 2.35, 1.8, 2.2,
        desc, font_size=9.5, color=LIGHT_GRAY, align="CENTER"))

# ================================================================
# SLIDE 8: Conclusion & Key Takeaways
# ================================================================
s8 = "slide_08"
all_requests.append({"createSlide": {
    "objectId": s8,
    "slideLayoutReference": {"predefinedLayout": "BLANK"},
}})
all_requests.append(bg(s8, DARK_BG))
all_requests.append(rect(s8, "s8_bar", 0, 0, 10, 0.06, ACCENT_RED))
all_requests.append(fill_shape("s8_bar", ACCENT_RED))
all_requests.extend(text_box(s8, "s8_title", 0.6, 0.25, 8.8, 0.5,
    "Conclusion & Key Takeaways", font_size=28, bold=True, color=WHITE))
all_requests.append(rect(s8, "s8_line", 0.6, 0.85, 2.0, 0.04, ACCENT_RED))
all_requests.append(fill_shape("s8_line", ACCENT_RED))

takeaways = [
    "Cybersecurity is a GRC imperative, not an isolated IT concern. Board-level\n"
    "oversight must prioritize cyber risk as existential organizational risk.",
    "Supply chain security is patient safety. A single vendor failure cascaded\n"
    "into 11,000+ cancelled appointments and one attributable death.",
    "Compliance as a checklist culture is insufficient. The absence of MFA \u2014\n"
    "a fundamental control \u2014 enabled catastrophic breach escalation.",
    "Proactive investment in ZTA, immutable backups, and vendor oversight\n"
    "transforms lessons into resilient frameworks protecting human lives.",
]
for i, text in enumerate(takeaways):
    y = 1.15 + i * 0.95
    circ_id = f"s8_circ{i}"
    all_requests.append({"createShape": {
        "objectId": circ_id,
        "shapeType": "ELLIPSE",
        "elementProperties": {
            "pageObjectId": s8,
            "size": {"width": {"magnitude": emu(0.4), "unit": "EMU"},
                     "height": {"magnitude": emu(0.4), "unit": "EMU"}},
            "transform": {"scaleX": 1, "scaleY": 1,
                          "translateX": emu(0.6), "translateY": emu(y + 0.05),
                          "unit": "EMU"},
        }
    }})
    all_requests.append(fill_shape(circ_id, ACCENT_RED))
    all_requests.extend(text_box(s8, f"s8_cn{i}", 0.6, y + 0.05, 0.4, 0.4,
        str(i + 1), font_size=14, bold=True, color=WHITE, align="CENTER"))
    all_requests.extend(text_box(s8, f"s8_tk{i}", 1.2, y, 8.2, 0.8,
        text, font_size=12, color=LIGHT_GRAY))

# Quote bar
all_requests.append(rect(s8, "s8_qbg", 1.5, 4.3, 7.0, 0.6, CARD_BG))
all_requests.append(fill_shape("s8_qbg", CARD_BG))
all_requests.extend(text_box(s8, "s8_quote", 1.7, 4.35, 6.6, 0.5,
    "\u201CCybersecurity is no longer an isolated IT concern "
    "but a fundamental GRC imperative.\u201D",
    font_size=11, bold=True, color=ACCENT_GOLD, align="CENTER"))
all_requests.append(rect(s8, "s8_bbar", 0, 5.35, 10, 0.08, ACCENT_BLUE))
all_requests.append(fill_shape("s8_bbar", ACCENT_BLUE))

# ================================================================
# Execute
# ================================================================
print(f"Sending {len(all_requests)} API requests...")
CHUNK = 500
for i in range(0, len(all_requests), CHUNK):
    chunk = all_requests[i:i + CHUNK]
    with_retry(lambda c=chunk: svc.presentations().batchUpdate(
        presentationId=pres_id, body={"requests": c}
    ).execute())
    print(f"  Batch {i // CHUNK + 1} done ({len(chunk)} requests)")

url = f"https://docs.google.com/presentation/d/{pres_id}/edit"
print(f"\nPresentation ready: {url}")
