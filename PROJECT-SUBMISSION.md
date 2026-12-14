# SiteProof — Project submission fields
Date: 12/14/2026
Logo: docs/logo.png (512x512 PNG)
Project name: SiteProof
Primary tag: choose closest available (suggested: DeFi / Real World / Infrastructure — pick from form list; topics: construction, verification/oracle if present)
One-liner: Construction milestone verification by validator consensus, so progress payments follow evidence, not say-so.
Description: SiteProof is for owners, architects, and contractors who release progress payments on disputed site reports. A project registers 2-6 weighted acceptance checks and thresholds. The contractor submits a milestone with public evidence URLs. GenLayer validators independently fetch the evidence, rate completion per check, and must agree on completion bands plus gate outcome; deterministic code derives READY, NEEDS_REVIEW, NOT_READY, or INCOMPLETE with the score withheld when evidence is insufficient. One appeal with new evidence is allowed. The live frontend reads StudioNet state and sends wallet-signed register, submit, and verify transactions. No custody; licensed inspection remains required.
Demo video: optional — leave blank or add YouTube/X after recording the live site flow.
How-to:
1. Open https://jkislew.github.io/siteproof/ and confirm the live seed project loads from StudioNet.
2. Connect a browser wallet; the app switches it to StudioNet.
3. Register a project with the prefilled checks, or use seed project ID 1.
4. Submit a milestone with public evidence URLs, then Verify by consensus and Read verdict.
Expected verification outcome: Seed project #1 (Demo Community Hall Phase 2) is visible on load; registering creates a new project ID, submitting creates a milestone, and verification stores READY, NEEDS_REVIEW, NOT_READY, or INCOMPLETE readable via get_verdict.
Contract link: https://explorer-studio.genlayer.com/address/0xCB43792277795bd61903e47819334441A121b6F2
Website: https://jkislew.github.io/siteproof/
GitHub / Evidence: https://github.com/jkislew/siteproof
