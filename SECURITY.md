# Reporting security vulnerabilities

Oracle values the independent security research community and believes that responsible disclosure of
security vulnerabilities helps us ensure the security and privacy of all our users.

Please do **not** open public issues for security problems.

## How to report

- Preferred: use **Report a vulnerability** under the *Security* tab of the affected repository
  (GitHub private vulnerability reporting).
- Alternatively, email [secalert_us@oracle.com](mailto:secalert_us@oracle.com). You may encrypt your
  report with Oracle's [PGP key](https://www.oracle.com/security-alerts/encryptionkey.html).

Include a description of the issue, steps to reproduce, affected versions and any known mitigations.
We will acknowledge your report and keep you informed of progress.

## Scope

Code in this organization is sample and reference material. Vulnerabilities in Oracle Cloud Infrastructure
services themselves should be reported through Oracle's
[Security Alerts](https://www.oracle.com/security-alerts/) process.

## Secure development

Contributors are expected to follow the
[Oracle Secure Coding Standards](https://www.oracle.com/corporate/security-practices/assurance/development/).
Never commit credentials, private keys, tenancy or compartment OCIDs of real environments, or customer data.
Secret scanning with push protection is enabled on every repository and will block such pushes.
