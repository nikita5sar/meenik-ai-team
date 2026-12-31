# Waitlist + 5-Question Survey — PrepAuth
**Live URL (GitHub Pages HTTPS):** https://nikita5sar.github.io/meenik-ai-team/waitlist-prepauth/
**Target Signups Before Full Real App Build:** 10

## Headline
Stop Losing Chair Time to Manual Dental Insurance Verification

## Subheadline
1-Tap mobile dental insurance eligibility verification and pre-auth checklist for solo dental practices.

## Key Benefits
- Snap a photo of any patient insurance card to instantly extract carrier ID and policy details.
- Generate instant pre-authorization checklists tailored to common dental procedures.
- Copy structured billing notes with 1-click for seamless practice management entry.

## 5 Validation Survey Questions
1. **Biggest problem with current/existing apps or tools?** *(Required)*
2. **Why do you want to try PrepAuth?** *(Required)*
3. **How soon do you need the complete app?** *(Required)*
   Options: This week | Within 2 weeks | Within 1 month | Just exploring
4. **Would you be willing to pay if it solves your problem?** *(Required)*
   Options: Yes monthly | Yes one-time | Maybe after free trial | Only free
5. **#1 must-have feature you want on Day 1?** *(Optional)*

## Instant Email Alert Setup (₹0 Free)
- **Option A (Recommended for privacy on public repo):** Create a free https://formspree.io form linked to your Gmail, copy its endpoint URL, and save it as GitHub Secret `FOUNDER_FORM_ENDPOINT`. Every signup + all 5 answers will land straight in your email inbox!
- **Option B (Google Form):** Use `google_form_questions.md` to create a Google Form in 60 seconds and turn on **Get email notifications for new responses**.
- **Option C (Privacy note):** Avoid putting your raw personal Gmail directly inside a public GitHub HTML file because anyone online can read it.

## Validation Checklist
- [ ] Confirmed unique product name PrepAuth across DNS and code repositories
- [ ] Created mobile-first Google-Form-style card layout with #0284c7 accent bar
- [ ] Included all 5 required validation questions with proper input types and validation
- [ ] Configured Formspree endpoint placeholder with custom subject hidden input
- [ ] Implemented safe localStorage fallback counter for zero-cost demo preview testing