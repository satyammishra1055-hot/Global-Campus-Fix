# Global Campus Fix — Completion Checklist

## Implemented in the supplied code
- [x] Responsive student, staff and admin interfaces
- [x] Student registration, login, logout and password hashing
- [x] Student complaint submission and unique tracking IDs
- [x] Agreed academic rooms and common facilities
- [x] Smart Class / Projector category
- [x] Up to 15 image uploads per complaint; camera/gallery input and preview
- [x] Private complaint-photo access checks
- [x] Individual complaints retained in database
- [x] Rule-based grouping for active complaints at the same location/category
- [x] Staff queue filtered by assigned department
- [x] Admin staff-account creation and department reassignment
- [x] Statuses: Pending, Assigned, In Progress, Resolved, Rejected
- [x] Required note for resolving/rejecting
- [x] Status history and in-app student/admin notifications
- [x] Student reopen request after a complaint is marked resolved
- [x] Resolution/evidence photo attachments
- [x] QR image generation for every configured room/facility
- [x] QR scan location prefill (after sign-in)
- [x] Admin overview, department workload, overdue count and CSV export
- [x] Scheduled escalation command (requires host scheduler)
- [x] CSRF protection and role-based route restrictions
- [x] SQLite default and MySQL connection configuration
- [x] README with Windows setup and deployment guidance

## Still required from the college / before real-world launch
- [ ] Confirm the room/facility list and actual equipment inventory with college
- [ ] Replace demo credentials; create real admin and staff accounts
- [ ] Decide who can see student names and uploaded photos
- [ ] Approve privacy notice, photo retention and complaint data policy
- [ ] Configure production SECRET_KEY and managed database
- [ ] Deploy to hosting and connect a permanent domain with HTTPS
- [ ] Configure persistent photo storage or object storage
- [ ] Configure hourly scheduled escalation job on the host
- [ ] Print and place final-domain QR codes at campus locations
- [ ] Test on Android/iPhone browsers and college network
- [ ] Test backup/restore and operational permissions
- [ ] Add email/SMS/WhatsApp notifications if the college requires them
- [ ] Add migrations, rate limiting, monitoring and a security review before handling real student data

## Known limitations (not falsely marked complete)
- [ ] AI/image-based duplicate detection — not implemented; current grouping is location + category rule-based
- [ ] True single repair-task workflow with explicit group-level assignment/closure — current group view summarizes individual reports; update each report separately
- [ ] Automated camera permission handling — browser prompts the user; actual camera availability depends on device/browser and HTTPS
- [ ] Charts beyond simple status/workload bars
- [ ] Email/SMS/WhatsApp delivery
- [ ] Student feedback/rating module
- [ ] QR bulk-print PDF export
