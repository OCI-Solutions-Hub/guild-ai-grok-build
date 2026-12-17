# <Solution name>

> Created from `solution-template`. Replace every `<…>` and delete this line.

<One paragraph: what this solution does, for whom, and which OCI services it uses.>

- **Guild:** `<guild>`
- **Repository:** `guild-<guild>-<solution>`
- **Owners:** see [.github/CODEOWNERS](.github/CODEOWNERS)
- **Status:** `<experimental | active | maintained | archived>`

## Getting started

A newcomer should be able to deploy or run this in under fifteen minutes.

```bash
git clone https://github.com/OCI-Solutions-Hub/guild-<guild>-<solution>.git
cd guild-<guild>-<solution>
make help
```

### Prerequisites

<Tools and versions, the OCI permissions needed, and anything that must exist beforehand.>

### Deploy or run

<The exact commands.>

## How it works

<Architecture in a few paragraphs or a diagram. Link to deeper documents under `docs/`.>

## Development

```bash
make ci      # install, lint and test: what the pipeline runs on every pull request
make lint
make test
```

The pipeline ([.github/workflows/ci.yml](.github/workflows/ci.yml)) looks at what the
repository contains and runs the checks for each language it finds:

| If the repository has | The pipeline runs | Tests are required |
|---|---|---|
| `pyproject.toml` or `requirements*.txt` | `ruff check`, `ruff format --check`, `pytest` | yes: `tests/` or `test_*.py` |
| `package.json` | `npm ci`, `npm run lint` if present, `npm test` | yes: a `test` script |
| `go.mod` | `gofmt`, `go vet`, `go test -race` | yes: `*_test.go` |
| `Cargo.toml` | `cargo fmt --check`, `cargo clippy -D warnings`, `cargo test` | yes: `#[test]` |
| `pom.xml` or `build.gradle(.kts)` (Java, Kotlin) | `mvn verify` or `gradle check` (the wrapper when committed), JDK 21 | yes: `src/test` |
| `*.tf` | `terraform fmt -check`, `terraform validate`, `terraform test` if present | recommended: `*.tftest.hcl` |
| `*.sh` | `shellcheck` | no |

A repository may hold several languages, and several projects of one language. A project
is found by its manifest, at the root or in any folder, and each one is installed, linted
and tested from its own folder, with its own tests:

```text
pyproject.toml          a Python service at the root
web/package.json        its front end
agent/go.mod            a Go agent
tools/cli/Cargo.toml    a Rust command-line tool
mobile/build.gradle.kts a Kotlin application
```

- A package that declares npm workspaces, a Cargo workspace and a multi-module Maven or
  Gradle build are each checked once, from their topmost folder.
- A nested Python project is a folder with its own `pyproject.toml`.
- Kotlin is built by Gradle or Maven like Java. Its linters (ktlint, detekt) run when the
  build applies them, as part of `check` or `verify`.

It also checks that the standard files are present (this README, `LICENSE.txt`,
`SECURITY.md`, `CONTRIBUTING.md`, `.github/CODEOWNERS`). A pull request merges only when
the `Required` check is green and a code owner has approved.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Security

See [SECURITY.md](SECURITY.md). Never commit credentials, private keys, real tenancy or
compartment OCIDs, or customer data.

## License

Copyright (c) 2026 Oracle and/or its affiliates.

Released under the Universal Permissive License v1.0 as shown at
<https://oss.oracle.com/licenses/upl/>. See [LICENSE.txt](LICENSE.txt).

## Disclaimer

ORACLE AND ITS AFFILIATES DO NOT PROVIDE ANY WARRANTY WHATSOEVER, EXPRESS OR IMPLIED, FOR
ANY SOFTWARE, MATERIAL OR CONTENT OF ANY KIND CONTAINED OR PRODUCED WITHIN THIS REPOSITORY,
AND IN PARTICULAR SPECIFICALLY DISCLAIM ANY AND ALL IMPLIED WARRANTIES OF TITLE,
NON-INFRINGEMENT, MERCHANTABILITY, AND FITNESS FOR A PARTICULAR PURPOSE. FURTHERMORE,
ORACLE AND ITS AFFILIATES DO NOT REPRESENT THAT ANY CUSTOMARY SECURITY REVIEW HAS BEEN
PERFORMED WITH RESPECT TO ANY SOFTWARE, MATERIAL OR CONTENT CONTAINED OR PRODUCED WITHIN
THIS REPOSITORY. IN ADDITION, AND WITHOUT LIMITING THE FOREGOING, THIRD PARTIES MAY HAVE
POSTED SOFTWARE, MATERIAL OR CONTENT TO THIS REPOSITORY WITHOUT ANY REVIEW. USE AT YOUR
OWN RISK.
