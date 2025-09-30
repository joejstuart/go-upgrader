# Go Upgrader

A Python tool for automatically upgrading Go module dependencies with intelligent testing and rollback capabilities.

## Overview

The Go Upgrader helps maintain Go projects by automatically upgrading dependencies while ensuring compatibility through testing. It supports multiple upgrade strategies and provides intelligent assistance when upgrades fail.

## Features

- **Multiple Upgrade Strategies**: Single, sequential, or batch module upgrades
- **Semantic Versioning Policies**: Control upgrade scope (patch, minor, major)
- **Go Version Constraints**: Skip modules requiring newer Go versions
- **Intelligent Testing**: Run custom test commands after upgrades
- **Protection System**: Preserve manual go.mod directives and comments
- **LLM Integration**: Generate prompts for fixing upgrade failures
- **Dry Run Mode**: Preview upgrades without making changes

## Installation

### Prerequisites

- Python 3.7+
- Go toolchain
- Access to your Go module repository

### Setup

#### Option 1: Install as a Package (Recommended)

```bash
# Install in development mode
pip install -e .

# Or install from source
pip install .
```

#### Option 2: Run from Source (Legacy)

If you prefer not to install the package, you can still run the original script:

```bash
# Install dependencies
pip install PyYAML

# Run the original script from your Go project directory
python llm_upgrader.py --dry-run
```

## Configuration

Create an `upgradebot.yaml` file in your project root:

```yaml
# Semantic versioning policy
semver_policy: minor  # patch, minor, major

# Maximum Go version constraint
max_go_version: "1.24.6"

# Upgrade strategy
upgrade_strategy: sequential  # single, sequential, batch

# Test commands to run after upgrades
test_commands:
  - "make test"
  - "make lint-fix"

# Protection settings
protection:
  preserve_manual_directives: true
  preserve_comments: true
  backup_go_mod: true
```

## Usage

### Basic Usage

#### If Installed as Package:

```bash
# Preview upgrades (dry run)
go-upgrader --dry-run

# Upgrade a single module
go-upgrader --strategy single

# Upgrade all modules sequentially
go-upgrader --strategy sequential

# Upgrade all modules at once
go-upgrader --strategy batch
```

#### If Running from Source:

```bash
# Preview upgrades (dry run)
python llm_upgrader.py --dry-run

# Upgrade a single module
python llm_upgrader.py --strategy single

# Upgrade all modules sequentially
python llm_upgrader.py --strategy sequential

# Upgrade all modules at once
python llm_upgrader.py --strategy batch
```

### Command Line Options

```bash
go-upgrader [OPTIONS]  # If installed as package
# OR
python llm_upgrader.py [OPTIONS]  # If running from source

Options:
  --module PATH           Specific module to upgrade
  --policy {patch,minor,major}  Upgrade policy (default: minor)
  --strategy {single,sequential,batch}  Upgrade strategy
  --timeout SECONDS      Test timeout (default: 900)
  --dry-run              Preview without making changes
  --include-indirect     Include indirect dependencies
  --help                 Show help message
```

### Examples

```bash
# Preview what would be upgraded
go-upgrader --dry-run --strategy sequential

# Upgrade only direct dependencies with patch policy
go-upgrader --policy patch --strategy sequential

# Upgrade a specific module
go-upgrader --module github.com/gin-gonic/gin --strategy single

# Include indirect dependencies
go-upgrader --include-indirect --strategy batch
```

## Upgrade Strategies

### Single Strategy
- Upgrades one module at a time
- Stops on first failure
- Best for: Testing compatibility of individual modules

### Sequential Strategy
- Upgrades all modules one by one
- Verifies each upgrade before proceeding
- Stops on first failure
- Best for: Maximum compatibility assurance

### Batch Strategy
- Upgrades all modules at once
- Verifies all upgrades together
- Best for: Fast upgrades when compatibility is known

## Protection System

The protection system preserves important go.mod directives:

- **Go version requirements** (`go 1.21`)
- **Toolchain directives** (`toolchain go1.21.0`)
- **Replace directives** (`replace github.com/old => github.com/new v1.0.0`)
- **Exclude directives** (`exclude github.com/module v1.0.0`)
- **Retract directives** (`retract v1.0.0`)
- **Protection comments** (`// LLM_UPGRADER_PROTECTION: ...`)

Add protection comments to your go.mod:
```go
// LLM_UPGRADER_PROTECTION: preserve_replace_directives
// LLM_UPGRADER_PROTECTION: backup_go_mod
```

## Testing

### Running Tests

```bash
# Install test dependencies
pip install -r requirements-test.txt

# Run all tests
pytest

# Run with coverage
pytest --cov=src

# Run specific test files
pytest tests/test_config.py
pytest tests/test_integration.py

# Run with verbose output
pytest -v

# Run only unit tests
pytest -m "not integration"
```

### Test Structure

```
tests/
├── conftest.py                    # Shared fixtures and configuration
├── test_config.py                 # Configuration loading tests
├── test_version_utils.py          # Version parsing and comparison tests
├── test_subprocess_utils.py       # Subprocess execution tests
├── test_module_operations.py      # Module discovery and filtering tests
├── test_file_operations.py        # Go.mod file management tests
├── test_upgrade_strategies.py     # Upgrade strategy tests
└── test_integration.py            # End-to-end workflow tests
```

### Test Categories

- **Unit Tests**: Test individual functions in isolation
- **Integration Tests**: Test complete workflows
- **Mock Tests**: Test with mocked external dependencies

### Coverage

The test suite provides comprehensive coverage of:
- Configuration loading and validation
- Version parsing and comparison
- Module discovery and filtering
- File operations and backup/restore
- Upgrade strategies and error handling
- End-to-end workflows

## Error Handling

When upgrades fail, the tool:

1. **Saves error logs** to `upgrade_fail.log`
2. **Generates LLM prompts** for fixing issues
3. **Provides context** about what was upgraded
4. **Suggests fixes** based on error patterns

Example LLM prompt:
```
--- Copy below into your fixer LLM ---
You are a senior Go maintainer. Fix compile/test failures caused by upgrading a single dependency.

CONTEXT:
- Module upgraded: github.com/gin-gonic/gin v1.9.0 -> v1.9.1
- This is a Go module upgrade that has caused test/compile failures
- You need to fix the code to work with the new version

RULES:
- Make MINIMAL changes - only fix what's broken
- Change code ONLY in packages/files shown in the error messages
...
```

## Troubleshooting

### Common Issues

1. **Go toolchain not found**
   ```bash
   # Ensure Go is in PATH
   go version
   ```

2. **Permission errors**
   ```bash
   # Ensure write permissions for go.mod
   chmod 644 go.mod
   ```

3. **Test failures**
   ```bash
   # Check test commands in configuration
   # Ensure test commands are valid
   make test  # or your configured test command
   ```

### Debug Mode

Enable verbose output:
```bash
python llm_upgrader.py --dry-run -v
```

## Contributing

### Development Setup

1. Clone the repository
2. Install development dependencies:
   ```bash
   pip install -r requirements-test.txt
   ```
3. Run tests to ensure everything works:
   ```bash
   pytest
   ```

### Code Quality

The project follows Python best practices:
- Type hints throughout
- Comprehensive test coverage
- Modular architecture
- Clear separation of concerns
- Proper error handling

### Adding Features

1. Add tests for new functionality
2. Update documentation
3. Ensure backward compatibility
4. Run full test suite

## License

Copyright The Conforma Contributors

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

SPDX-License-Identifier: Apache-2.0
