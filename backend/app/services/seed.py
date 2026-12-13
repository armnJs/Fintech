from datetime import date, datetime, timedelta, timezone
import uuid
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    Case,
    FieldLog,
    LearningEvent,
    Nudge,
    Payment,
    PromiseToPay,
    SystemConfig,
    User,
)
from app.security import encrypt_phone, hash_password, write_audit_log
from app.services.allocation import pick_best_agent
from app.services.sentiment import analyze_sentiment
from app.services.scoring import DEFAULT_WEIGHTS, score_case


def seed_database(db: Session) -> None:
    if db.query(User).count() > 0:
        return

    config = SystemConfig(
        id=1,
        default_emi_threshold=3,
        quiet_start_hour=19,
        quiet_end_hour=8,
        max_nudges_per_week=3,
        risk_weights=dict(DEFAULT_WEIGHTS),
        data_retention_days=2555,
        simulated_hour_override=None,
    )
    db.add(config)
    db.flush()

    default_password_hash = hash_password("RecoverIQ@2026")
    users = [
        User(
            id="usr-agent-1",
            username="arjun.mehta",
            password_hash=default_password_hash,
            name="Arjun Mehta (Field Officer - Mumbai)",
            role="AGENT",
            pincodes=["400001", "400012", "400050", "400076", "411001"],
            dpd_buckets=["31-60", "61-90", "90+"],
            region_city="Mumbai",
            region_state="Maharashtra",
            performance_score=91.5,
        ),
        User(
            id="usr-agent-2",
            username="priya.nair",
            password_hash=default_password_hash,
            name="Priya Nair (Field Officer - South/West)",
            role="AGENT",
            pincodes=["560001", "560034", "600001", "600028", "500001"],
            dpd_buckets=["1-30", "31-60", "61-90"],
            region_city="Bengaluru",
            region_state="Karnataka",
            performance_score=88.0,
        ),
        User(
            id="usr-agent-3",
            username="rohit.sharma",
            password_hash=default_password_hash,
            name="Rohit Sharma (Field Officer - North)",
            role="AGENT",
            pincodes=["110001", "110016", "302001", "380009"],
            dpd_buckets=["31-60", "61-90", "90+"],
            region_city="Delhi",
            region_state="Delhi",
            performance_score=85.5,
        ),
        User(
            id="usr-l1-mgr",
            username="kavita.desai",
            password_hash=default_password_hash,
            name="Kavita Desai (L1 Collections Manager)",
            role="L1_MGR",
            pincodes=[],
            dpd_buckets=["1-30", "31-60", "61-90", "90+"],
            region_city="Mumbai",
            region_state="Maharashtra",
            performance_score=94.0,
        ),
        User(
            id="usr-l2-mgr",
            username="vikram.iyer",
            password_hash=default_password_hash,
            name="Vikram Iyer (L2 Regional Head)",
            role="L2_MGR",
            pincodes=[],
            dpd_buckets=["1-30", "31-60", "61-90", "90+"],
            region_city="Bengaluru",
            region_state="Karnataka",
            performance_score=96.0,
        ),
        User(
            id="usr-exec",
            username="ananya.rao",
            password_hash=default_password_hash,
            name="Ananya Rao (Chief Risk & Collections Officer)",
            role="EXEC",
            pincodes=[],
            dpd_buckets=["1-30", "31-60", "61-90", "90+"],
            region_city="Mumbai",
            region_state="Maharashtra",
            performance_score=98.0,
        ),
    ]
    db.add_all(users)
    db.flush()

    initial_accounts = [
        ("LN-IN-1001", "Ramesh Kulkarni", "+919820114210", "Mumbai", "Maharashtra", "400001", "MSME Working Capital", 96, 4, 18500, 74000, "IN_PROGRESS", "Salary delayed, will arrange partial payment by Friday", "en", 18.9388, 72.8354),
        ("LN-IN-1002", "Suresh Patil", "+919820445512", "Mumbai", "Maharashtra", "400050", "Two-Wheeler Loan", 68, 3, 4200, 12600, "PTP_LOGGED", "कल पगार आने पर भर दूंगा", "hi", 19.0596, 72.8295),
        ("LN-IN-1003", "Meera Krishnan", "+919845129088", "Bengaluru", "Karnataka", "560001", "Personal Loan", 22, 1, 9500, 9500, "OPEN", "Will pay via UPI payment link tonight", "en", 12.9716, 77.5946),
        ("LN-IN-1004", "Aravind Swamy", "+919840998123", "Chennai", "Tamil Nadu", "600001", "Consumer Durable", 112, 5, 6800, 34000, "ESCALATED", "Lost job last month, no money right now", "en", 13.0827, 80.2707),
        ("LN-IN-1005", "Neha Verma", "+919811223344", "Delhi", "Delhi", "110001", "Personal Loan", 48, 2, 14000, 28000, "OPEN", "Hospital emergency in family, requesting 5 days", "en", 28.6139, 77.2090),
        ("LN-IN-1006", "Farhan Siddiqui", "+919892334455", "Pune", "Maharashtra", "411001", "Auto Loan", 18, 1, 12200, 12200, "PAID", "Paid full EMI via UPI link immediately", "en", 18.5204, 73.8567),
        ("LN-IN-1007", "Lakshmi Reddy", "+919849001122", "Hyderabad", "Telangana", "500001", "Gold-Backed Business", 74, 3, 21000, 63000, "IN_PROGRESS", "Customer requested callback after audit", "en", 17.3850, 78.4867),
        ("LN-IN-1008", "Devendra Rathore", "+919829556677", "Jaipur", "Rajasthan", "302001", "Tractor Loan", 84, 3, 19500, 58500, "DISPUTED", "Borrower claims April EMI was debited twice (dispute)", "en", 26.9124, 75.7873),
        ("LN-IN-1009", "Pooja Patel", "+919825667788", "Ahmedabad", "Gujarat", "380009", "Personal Loan", 14, 1, 7500, 7500, "OPEN", "Salary credited today, ready to pay", "en", 23.0225, 72.5714),
        ("LN-IN-1010", "Kiran Deshmukh", "+919821778899", "Mumbai", "Maharashtra", "400076", "Home Improvement", 42, 2, 16000, 32000, "OPEN", "उद्या पैसे देणार आहे", "mr", 19.1176, 72.9060),
        ("LN-IN-1011", "Anjali Menon", "+919847001122", "Kochi", "Kerala", "682001", "Personal Loan", 16, 1, 8200, 8200, "PAID", "Paid via UPI link, thank you", "en", 9.9312, 76.2673),
        ("LN-IN-1012", "Rohit Hooda", "+919812002233", "Gurugram", "Haryana", "122001", "Auto Loan", 19, 1, 13500, 13500, "OPEN", "Will pay by evening via UPI", "en", 28.4595, 77.0266),
        ("LN-IN-1013", "Gurpreet Singh", "+919814003344", "Ludhiana", "Punjab", "141001", "MSME Working Capital", 24, 1, 15000, 15000, "PTP_LOGGED", "Promised payment tomorrow morning", "en", 30.9010, 75.8573),
        ("LN-IN-1014", "Vivek Tiwari", "+919826004455", "Indore", "Madhya Pradesh", "452001", "Two-Wheeler Loan", 44, 2, 4800, 9600, "IN_PROGRESS", "Requested callback on Friday", "en", 22.7196, 75.8577),
        ("LN-IN-1015", "Amitabh Shukla", "+919839005566", "Lucknow", "Uttar Pradesh", "226001", "Personal Loan", 51, 2, 9200, 18400, "OPEN", "Waiting for salary clearance", "en", 26.8467, 80.9462),
        ("LN-IN-1016", "Srinivas Rao", "+919848006677", "Visakhapatnam", "Andhra Pradesh", "530001", "Consumer Durable", 39, 2, 5400, 10800, "IN_PROGRESS", "Will check bank balance and update", "en", 17.6868, 83.2185),
        ("LN-IN-1017", "Deepak Rawat", "+919837007788", "Dehradun", "Uttarakhand", "248001", "Home Improvement", 46, 2, 11000, 22000, "OPEN", "Out of station, returning Monday", "en", 30.3165, 78.0322),
        ("LN-IN-1018", "Manoj Kumar", "+919431008899", "Patna", "Bihar", "800001", "Personal Loan", 98, 4, 8900, 35600, "ESCALATED", "Cannot pay right now, business closed", "en", 25.5941, 85.1376),
        ("LN-IN-1019", "Sanjay Oraon", "+919431119900", "Ranchi", "Jharkhand", "834001", "Two-Wheeler Loan", 88, 3, 3900, 11700, "ESCALATED", "Refused to commit date, no money", "en", 23.3441, 85.3096),
        ("LN-IN-1020", "Subhajit Chatterjee", "+919830001122", "Kolkata", "West Bengal", "700001", "MSME Working Capital", 104, 4, 17500, 70000, "IN_PROGRESS", "Cannot pay full amount, dispute on interest", "en", 22.5726, 88.3639),
        ("LN-IN-1021", "Biswajit Mohanty", "+919437002233", "Bhubaneswar", "Odisha", "751001", "Personal Loan", 92, 4, 7600, 30400, "ESCALATED", "Lost job, unable to pay EMI", "en", 20.2961, 85.8245),
        ("LN-IN-1022", "Pranjal Bora", "+919435003344", "Guwahati", "Assam", "781001", "Auto Loan", 82, 3, 12800, 38400, "IN_PROGRESS", "Floods affected shop, cannot pay this month", "en", 26.1445, 91.7362),
        ("LN-IN-1023", "Rakesh Sahu", "+919425004455", "Raipur", "Chhattisgarh", "492001", "Tractor Loan", 95, 4, 16200, 64800, "ESCALATED", "Refused payment, angry on call", "en", 21.2514, 81.6296),
    ]

    now = datetime.now(timezone.utc)
    cases_map = {}

    for idx, row in enumerate(initial_accounts):
        (
            acc, name, phone, city, state, pin, ltype, dpd, missed, emi, overdue,
            status, note, lang, lat, lng
        ) = row
        sent_label, sent_score = analyze_sentiment(note)
        scored = score_case(
            dpd=dpd,
            missed_emis=missed,
            overdue_amount=overdue,
            broken_ptps=1 if status == "ESCALATED" else 0,
            sentiment_label=sent_label,
            status=status,
            config=config,
        )
        assigned = None
        if scored["channel"] == "FIELD_AGENT":
            assigned = pick_best_agent(
                db,
                pincode=pin,
                city=city,
                state=state,
                dpd_bucket=scored["dpd_bucket"],
                risk_score=scored["risk_score"],
            )

        case = Case(
            id=f"case-{idx+1:03d}",
            account_no=acc,
            borrower_name=name,
            phone_encrypted=encrypt_phone(phone),
            city=city,
            state=state,
            pincode=pin,
            loan_type=ltype,
            dpd=dpd,
            dpd_bucket=scored["dpd_bucket"],
            missed_emis=missed,
            emi_amount=emi,
            overdue_amount=overdue,
            risk_score=scored["risk_score"],
            risk_tier=scored["risk_tier"],
            risk_reasons=scored["risk_reasons"],
            next_best_action=scored["next_best_action"],
            is_default=scored["is_default"],
            channel=scored["channel"],
            assigned_agent_id=assigned.id if assigned else None,
            status=status,
            dispute_reason="Duplicate bank debit claimed by borrower" if status == "DISPUTED" else None,
            dispute_owner_id="usr-l1-mgr" if status == "DISPUTED" else None,
            sentiment_label=sent_label,
            sentiment_score=sent_score,
            created_at=now - timedelta(days=5),
            updated_at=now - timedelta(hours=idx + 1),
        )
        db.add(case)
        db.flush()
        cases_map[acc] = case

        actor_id = assigned.id if assigned else "usr-agent-1"
        db.add(
            FieldLog(
                client_event_uuid=str(uuid.uuid4()),
                case_id=case.id,
                agent_id=actor_id,
                visit_type="FIELD_VISIT" if scored["channel"] == "FIELD_AGENT" else "PHONE_CALL",
                gps_lat=lat,
                gps_lng=lng,
                checked_in_at=now - timedelta(hours=idx + 2),
                note_text=note,
                note_language=lang,
                sentiment_label=sent_label,
                sentiment_score=sent_score,
                synced_from_offline=False,
            )
        )
        write_audit_log(
            db,
            actor=None,
            actor_role="SYSTEM",
            action="CASE_INTAKE_SEEDED",
            case_id=case.id,
            old_state=None,
            new_state={"account_no": acc, "channel": scored["channel"], "risk_score": scored["risk_score"]},
        )

    # Seed PTPs (1 pending due yesterday for instant "Simulate Next Day" demo, 1 kept, 1 broken)
    db.add_all([
        PromiseToPay(
            id="ptp-001",
            client_event_uuid=str(uuid.uuid4()),
            case_id=cases_map["LN-IN-1002"].id,
            agent_id="usr-agent-1",
            promised_amount=4200,
            promised_date=date.today() - timedelta(days=1),
            status="PENDING",
        ),
        PromiseToPay(
            id="ptp-002",
            client_event_uuid=str(uuid.uuid4()),
            case_id=cases_map["LN-IN-1004"].id,
            agent_id="usr-agent-2",
            promised_amount=6800,
            promised_date=date.today() - timedelta(days=4),
            status="BROKEN",
            escalated_to_id="usr-l1-mgr",
            escalation_level=1,
        ),
        PromiseToPay(
            id="ptp-003",
            client_event_uuid=str(uuid.uuid4()),
            case_id=cases_map["LN-IN-1006"].id,
            agent_id="usr-agent-1",
            promised_amount=12200,
            promised_date=date.today() - timedelta(days=2),
            status="KEPT",
        ),
    ])

    # Seed Payments (1 CONFIRMED with receipt, 1 INITIATED awaiting webhook!)
    db.add_all([
        Payment(
            id="pay-001",
            case_id=cases_map["LN-IN-1006"].id,
            gateway_txn_id="TXN-RAZOR-9001",
            amount=12200,
            method="PAYMENT_LINK",
            status="CONFIRMED",
            receipt_no="RCPT-RIQ-2026-0001",
            confirmed_at=now - timedelta(days=1),
        ),
        Payment(
            id="pay-002",
            case_id=cases_map["LN-IN-1003"].id,
            gateway_txn_id="TXN-RAZOR-DEMO-1003",
            amount=9500,
            method="PAYMENT_LINK",
            status="INITIATED",
        ),
    ])

    # Mark 3 agent-assigned cases as PAID for realistic leaderboard & collection rate
    for acc_no, agent_id, pay_id, txn_id, rcpt_no, amt, days_ago in [
        ("LN-IN-1010", "usr-agent-1", "pay-003", "TXN-RAZOR-9003", "RCPT-RIQ-2026-0002", 32000, 2),
        ("LN-IN-1012", "usr-agent-2", "pay-004", "TXN-RAZOR-9004", "RCPT-RIQ-2026-0003", 13500, 1),
        ("LN-IN-1013", "usr-agent-3", "pay-005", "TXN-RAZOR-9005", "RCPT-RIQ-2026-0004", 15000, 3),
    ]:
        c = cases_map[acc_no]
        c.assigned_agent_id = agent_id
        c.status = "PAID"
        c.overdue_amount = 0.0
        db.add(
            Payment(
                id=pay_id,
                case_id=c.id,
                gateway_txn_id=txn_id,
                amount=amt,
                method="UPI",
                status="CONFIRMED",
                receipt_no=rcpt_no,
                confirmed_at=now - timedelta(days=days_ago),
            )
        )

    # Seed Nudges (Digital Self-Cure trail)
    db.add_all([
        Nudge(
            case_id=cases_map["LN-IN-1003"].id,
            channel="WHATSAPP",
            payment_link="https://pay.recoveriq.demo/TXN-RAZOR-DEMO-1003",
            message_body="Dear Meera, your EMI of Rs.9,500 is 22 days past due. Pay securely via UPI link.",
            status="SENT",
            sent_at=now - timedelta(hours=10),
        ),
        Nudge(
            case_id=cases_map["LN-IN-1009"].id,
            channel="SMS",
            payment_link="https://pay.recoveriq.demo/LN-IN-1009",
            message_body="Dear Pooja, pay Rs.7,500 on Recover-IQ secure link to clear DPD 14.",
            status="SENT",
            sent_at=now - timedelta(hours=6),
        ),
    ])

    # Seed 1 learning event for manager visibility
    db.add(
        LearningEvent(
            case_id=cases_map["LN-IN-1006"].id,
            outcome_type="PAYMENT_CONFIRMED",
            previous_weights=dict(DEFAULT_WEIGHTS),
            new_weights=dict(DEFAULT_WEIGHTS),
            delta_summary="Baseline model calibrated from LN-IN-1006 digital self-cure closure.",
            manager_reviewed=True,
        )
    )

    db.commit()
