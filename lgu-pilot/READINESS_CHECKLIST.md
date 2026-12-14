# Pilot readiness checklist

A pilot starts only when every item is ticked. Items are grouped into the
people, process and technical conditions a practical pilot needs. Tick them
in a copy kept with the pilot's records, not in this file.

## People

- [ ] A participating LGU office has agreed in writing to the pilot terms: free,
      voluntary, can stop at any time, no adoption or endorsement implied (A8, A9)
- [ ] A named person for each role in [ROLES.md](ROLES.md), with encoder,
      submitter and reviewer being different people (A2)
- [ ] Each person has had the 60-minute walkthrough and can explain what
      "Verified" does and does not mean
- [ ] The data protection officer has reviewed [DATA_HANDLING.md](DATA_HANDLING.md) (A5)
- [ ] A TALA team contact for support during the pilot, with response times agreed

## Process

- [ ] Up to 3 projects chosen; each already public (A1)
- [ ] For each project, the documents to upload are listed and cleared for disclosure
- [ ] Project and milestone records prepared by the encoder and checked by the reviewer
- [ ] Response times in [ROLES.md](ROLES.md) agreed
- [ ] Weekly audit-trail check scheduled (separation of duties)
- [ ] Correction, withdrawal and mismatch procedures in [WORKFLOW.md](WORKFLOW.md) walked through once
- [ ] Close-out date set; what happens to files at close-out agreed in writing

## Technical

- [ ] Separate pilot deployment: own database, storage bucket, Stellar Testnet key
- [ ] `TALA_PILOT_MODE=1` on the backend; frontend built with `REACT_APP_PILOT_MODE=1`
- [ ] `GET /api/` reports `"pilot_mode": true`
- [ ] No demo data loaded (`seed_data.py` not run); no demo accounts exist
- [ ] One named account per person; strong passwords set by the holders
- [ ] New random `JWT_SECRET`; `CORS_ORIGINS` set to the pilot frontend only
- [ ] HTTPS on frontend and API; storage bucket not public
- [ ] Rate limiting on public routes at the reverse proxy
- [ ] Daily database backup, restore tested once
- [ ] If the Soroban contract is used: only the pilot backend's key is an attester
- [ ] `python pilot_readiness.py --check` passes on the deployed revision and
      [ACCESS_REVIEW.md](ACCESS_REVIEW.md) has been read by the system administrator
- [ ] One test package attested and verified end to end on the pilot deployment,
      then left as a visible test record
