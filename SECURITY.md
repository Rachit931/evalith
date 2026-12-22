# Security Policy

## Supported versions

Evalith is pre-alpha software. Security fixes are applied to the `main` branch
only until the first stable release.

| Version | Supported |
| ------- | --------- |
| 0.1.x   | Yes       |

## Reporting a vulnerability

Please **do not** open a public issue for security vulnerabilities.

Report privately through GitHub's
[private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
for this repository. If that is unavailable, contact the maintainers directly
and include:

- A description of the issue and its potential impact.
- Steps to reproduce, or a proof-of-concept.
- The affected version or commit.
- Any suggested mitigation.

We aim to acknowledge reports within five working days and to publish a
coordinated disclosure once a fix is available.

## Threat model

Evalith executes evaluation code and, in future phases, will call LLM providers
and third-party agent frameworks. Relevant risks include:

- **Untrusted datasets.** Dataset files are parsed as data. Evalith does not
  execute dataset content, but malformed or extremely large inputs can exhaust
  memory. Only load datasets you trust, or run them in a sandbox.
- **Untrusted agent code.** Evalith invokes agents in-process. An agent has the
  same privileges as the process running the evaluation, including filesystem
  and network access. Run untrusted agents inside a container or VM.
- **Secrets in traces.** Traces may contain prompts, tool arguments, and tool
  results. Do not commit traces or reports that include credentials, and scrub
  data before sharing reproductions.
- **Prompt injection.** LLM-as-a-judge evaluators will consume model output as
  input. Treat judge outputs as untrusted data and never use them to authorise
  actions.

## Scope

In scope: vulnerabilities in Evalith's own code (path handling, serialization,
dependency misuse, injection into generated reports).

Out of scope: vulnerabilities in agents under evaluation, in third-party
frameworks, or in LLM providers; findings that require running untrusted code
with privileges the operator already granted it.
