# Security policy

SF Flux is a blueprint: it runs inside your Home Assistant, sends nothing outside, and only ever calls `homeassistant.turn_on` / `homeassistant.turn_off` on the loads you pick.

## Reporting a vulnerability
Please **do not open a public issue** for a security problem. Use GitHub's private reporting: **Security → Report a vulnerability** on this repository. Say which version you use, the configuration or entity state that triggers it, and what you observed. SF Flux is maintained by one person: expect an answer as soon as possible, not a guaranteed delay. Fixes are made on the latest version only.

## Out of scope
Anyone who can edit your dashboards or automations can already call any service: this is how Home Assistant works, not a vulnerability of SF Flux.
