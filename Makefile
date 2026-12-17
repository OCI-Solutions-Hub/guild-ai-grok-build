# The contract of every repository: `make ci` is what the pipeline's checks amount to, so a
# change that passes here passes there. Each target acts on the languages the repository
# has, and on every project of each language, at the root or in any folder.
SHELL := /bin/bash
.DEFAULT_GOAL := help

# The folders that hold the files named by a git pathspec.
dirs = $(shell git ls-files -- $(1) 2>/dev/null | xargs -n1 dirname 2>/dev/null | LC_ALL=C sort -u)
# Of a sorted list of folders, the ones that are not inside another one of the list.
topmost = awk '{k=1; for (r in s) if (r=="." || index($$0, r"/")==1) k=0; if (k) {s[$$0]=1; print}}'

# Python: every pyproject.toml; the root too when it has requirements*.txt or only loose files.
HAS_PYTHON  := $(shell git ls-files -- 'pyproject.toml' '*/pyproject.toml' 'requirements*.txt' '*.py' 2>/dev/null | head -1)
PY_PROJECTS := $(call dirs,'pyproject.toml' '*/pyproject.toml')
ifeq ($(wildcard pyproject.toml),)
ifneq ($(wildcard requirements*.txt),)
PY_PROJECTS := . $(PY_PROJECTS)
endif
endif
ifneq ($(HAS_PYTHON),)
ifeq ($(strip $(PY_PROJECTS)),)
PY_PROJECTS := .
endif
endif

NODE_PACKAGES := $(call dirs,'package.json' '*/package.json')
GO_MODULES    := $(call dirs,'go.mod' '*/go.mod')
# A crate that belongs to a workspace is checked with its workspace, once.
RUST_ROOTS    := $(shell for m in $$(git ls-files -- 'Cargo.toml' '*/Cargo.toml' 2>/dev/null); do \
                   cargo locate-project --workspace --manifest-path "$$m" --message-format plain 2>/dev/null || echo "$$PWD/$$m"; \
                 done | xargs -n1 dirname 2>/dev/null | LC_ALL=C sort -u)
# Java and Kotlin: every Maven or Gradle build, from its topmost folder.
JVM_BUILDS    := $(shell git ls-files -- 'pom.xml' '*/pom.xml' 'build.gradle' '*/build.gradle' 'build.gradle.kts' '*/build.gradle.kts' \
                   'settings.gradle' '*/settings.gradle' 'settings.gradle.kts' '*/settings.gradle.kts' 2>/dev/null \
                   | xargs -n1 dirname 2>/dev/null | LC_ALL=C sort -u | $(topmost))
HAS_TERRAFORM := $(shell git ls-files '*.tf' 2>/dev/null | head -1)
HAS_SHELL     := $(shell git ls-files '*.sh' 2>/dev/null | head -1)

# Runs $(2) in every package.json's folder, saying $(1). A package that declares npm
# workspaces is run once; the packages below it are its workspaces and are skipped.
define each_node_package
set -e; workspaces=""; for d in $(NODE_PACKAGES); do \
  inside=""; for r in $$workspaces; do case "$$d" in "$$r"/*) inside=1;; esac; [ "$$r" != . ] || inside=1; done; \
  [ -z "$$inside" ] || continue; \
  if (cd "$$d" && node -e 'process.exit(require("./package.json").workspaces ? 0 : 1)'); then workspaces="$$workspaces $$d"; fi; \
  echo "==> $(1) $$d"; (cd "$$d" && $(2)); \
done
endef

.PHONY: help install lint test ci integration

help: ## show this help
	@awk 'BEGIN {FS = ":.*##"} /^[a-zA-Z_-]+:.*##/ {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## install what the checks need
ifneq ($(strip $(PY_PROJECTS)),)
	@set -e; for d in $(PY_PROJECTS); do echo "==> install $$d"; (cd "$$d" && \
	  if [ -f pyproject.toml ]; then uv sync --all-extras --dev; \
	  else uv venv -q; for r in requirements*.txt; do [ ! -f "$$r" ] || uv pip install -q -r "$$r"; done; fi); done
endif
ifneq ($(strip $(NODE_PACKAGES)),)
	@$(call each_node_package,install,if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund; fi)
endif
	@true

lint: ## lint every language the repository has
ifneq ($(HAS_PYTHON),)
	uvx ruff check .
	uvx ruff format --check .
endif
ifneq ($(strip $(NODE_PACKAGES)),)
	@$(call each_node_package,lint,npm run lint --if-present)
endif
ifneq ($(strip $(GO_MODULES)),)
	@set -e; for d in $(GO_MODULES); do echo "==> gofmt, go vet $$d"; (cd "$$d" && \
	  u=$$(gofmt -l .) && if [ -n "$$u" ]; then echo "not formatted with gofmt:"; echo "$$u"; exit 1; fi && go vet ./...); done
endif
ifneq ($(strip $(RUST_ROOTS)),)
	@set -e; for d in $(RUST_ROOTS); do echo "==> cargo fmt, clippy $$d"; (cd "$$d" && \
	  cargo fmt --all -- --check && cargo clippy --all-targets --all-features -- -D warnings); done
endif
ifneq ($(HAS_TERRAFORM),)
	terraform fmt -check -recursive -diff
endif
ifneq ($(HAS_SHELL),)
	git ls-files -z '*.sh' | xargs -0 shellcheck
endif
	@true

test: ## run the tests of every language the repository has
ifneq ($(strip $(PY_PROJECTS)),)
	@set -e; for d in $(PY_PROJECTS); do echo "==> pytest $$d"; ignore=""; \
	  for o in $(PY_PROJECTS); do [ "$$o" != "$$d" ] || continue; \
	    if [ "$$d" = . ]; then ignore="$$ignore --ignore=$$o"; else case "$$o" in "$$d"/*) ignore="$$ignore --ignore=$${o#"$$d"/}";; esac; fi; done; \
	  (cd "$$d" && uv run --with pytest pytest -q $$ignore); done
endif
ifneq ($(strip $(NODE_PACKAGES)),)
	@$(call each_node_package,test,npm test)
endif
ifneq ($(strip $(GO_MODULES)),)
	@set -e; for d in $(GO_MODULES); do echo "==> go test $$d"; (cd "$$d" && go test -race ./...); done
endif
ifneq ($(strip $(RUST_ROOTS)),)
	@set -e; for d in $(RUST_ROOTS); do echo "==> cargo test $$d"; (cd "$$d" && cargo test --all-features); done
endif
ifneq ($(strip $(JVM_BUILDS)),)
	@set -e; for d in $(JVM_BUILDS); do echo "==> build, check and test $$d"; (cd "$$d" && \
	  if [ -f pom.xml ]; then if [ -x ./mvnw ]; then ./mvnw -B -ntp verify; else mvn -B -ntp verify; fi; \
	  else if [ -x ./gradlew ]; then ./gradlew --no-daemon check; else gradle --no-daemon check; fi; fi); done
endif
ifneq ($(HAS_TERRAFORM),)
	@set -e; for d in $$(git ls-files '*.tf' | xargs -n1 dirname | sort -u); do \
	  echo "==> terraform validate $$d"; terraform -chdir=$$d init -backend=false -input=false >/dev/null; terraform -chdir=$$d validate; \
	done
endif
	@true

ci: install lint test ## install, lint and test: what the pipeline runs

# Not part of `ci`: it drives the real grok command against OCI Generative AI, which needs a
# credential and is billed. See docs/testing.md.
integration: ## the real grok command against OCI (needs grok and OCI_GENAI_API_KEY)
	uv run --with pytest pytest tests/integration -m integration -v
