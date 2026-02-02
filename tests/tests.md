# AI-CMDB Test Suite Documentation

## Overview

To run all tests:

```bash
pytest
```

### Coverage

- 100+ tests spanning Layers 1-5
- Multiple file formats: JSON, CSV, YAML, TXT
- All CI types: Devices, Users, Apps
- Both positive and negative (errors handled) test scenarios

### Test Architecture

- **Layer isolation**: Each layer tested independently
- **Database isolation**: Separate test databases per test
- **Pytest best practices**: Clear naming, grouping by functionality
- **Flexible execution**: Run by layer, group, or individual test
- **CI/CD ready**: Fast, deterministic, no external dependencies

| Test File | Layer | Focus Area | Test Count |
|-----------|-------|------------|------------|
| `test_api.py` | Layer 1 | REST API endpoints | 23 tests |
| `test_layer2.py` | Layer 2 | Data extraction & normalization | 20 tests |
| `test_layer3.py` | Layer 3 | Schema validation | 3 tests |
| `test_layer4.py` | Layer 4 | Database operations & relationships | 19 tests |
| `test_layer5.py` | Layer 5 | NL query translation & security | 42 tests |

### Core Functionality Testing

- **File ingestion workflows**: AI-powered extraction and normalization
- **CRUD operations**: Create, Read, Update, Delete with validation
- **Relationship management**: 1:N, M:N, self-referential, circular dependencies
- **Natural language queries**: 40+ legit and malicious query scenarios
- **AI fallback mechanisms**: Handles non-standard field names and unstructured data
- **Dynamic relationships**: Config-driven relationship injection validation

### Security Hardening

- **SQL injection prevention**: DROP, DELETE, UNION, semicolon attacks, comment bypasses
- **Prompt injection blocking**: Instruction manipulation, DoS attempts, control characters
- **Access control**: Table whitelisting, read-only enforcement
- **Case-insensitive security**: "DROP" vs "drop" variations blocked

### Edge Case Handling

- Empty files, corrupted JSON, malformed CSV/YAML
- Duplicate records (hostnames, emails)
- Missing relationships and orphaned records
- Unsupported file formats
- Headers-only CSV files
- Deeply nested JSON structures (5+ levels)
- Null values and type mismatches

## Layer 1: API Tests (`test_api.py`)

### Group 1: Basic Ingestion (3 tests)

Tests core ingestion functionality for each CI type.

- **`test_ingest_devices`** - Ingest devices from CSV
- **`test_ingest_users`** - Ingest users from unstructured text
- **`test_ingest_apps`** - Ingest apps from CSV

### Group 2: Malformed Uploads (6 tests)

Tests how the API handles invalid or corrupted input files.

- **`test_ingest_invalid_ci_type`** - Reject invalid CI types (e.g., `/ingest/invalid_type`)
- **`test_ingest_corrupted_json`** - Handle JSON with syntax errors
- **`test_ingest_invalid_csv`** - Handle CSV with inconsistent columns
- **`test_ingest_empty_file`** - Handle completely empty files
- **`test_ingest_csv_headers_only`** - Handle CSV with headers but no data
- **`test_ingest_unsupported_file_extension`** - Reject unsupported formats (e.g., `.pdf`)

### Group 3: Duplicate Handling (2 tests)

Tests how the system handles duplicate records.

- **`test_ingest_duplicate_device`** - Prevent duplicate hostnames
- **`test_ingest_duplicate_user_email`** - Prevent duplicate emails

### Group 4: Relationship Handling (3 tests)

Tests cross-CI relationships during ingestion.

- **`test_ingest_device_with_nonexistent_user`** - Device references missing user
- **`test_ingest_user_with_app_auto_creation`** - User references apps that get auto-created
- **`test_ingest_device_then_assign_user`** - Sequential ingestion with linking

### Group 5: Retrieval Operations (3 tests)

Tests GET endpoints for fetching CI data.

- **`test_list_collections`** - GET `/devices`, `/users`, `/apps`
- **`test_get_ci_by_id_detail`** - GET `/ci/{type}/{id}` with 404 handling
- **`test_404_for_nonexistent_ci`** - Proper 404 responses

### Group 6: Natural Language Queries (3 tests)

Tests the `/ask` endpoint for intelligent querying.

- **`test_ask_mfa_query`** - "Which users don't have MFA?"
- **`test_ask_device_ip_query`** - "What is the IP of web-srv-01?"
- **`test_ask_invalid_scope`** - Out-of-scope questions rejected

### Group 7: API Response Validation (3 tests)

Tests that all API responses follow correct schemas.

- **`test_ingest_response_structure`** - Verify ingestion response schema
- **`test_get_device_response_structure`** - Verify GET response schema
- **`test_ask_endpoint_response_structure`** - Verify `/ask` response schema

---

## Layer 2: Extraction & Normalization Tests (`test_layer2.py`)

### Group 1: File Format Tests (5 tests)

Tests extraction from different file formats using sample data.

- **`test_ingest_raw_data_success[sample_app.json]`** - Extract apps from JSON
- **`test_ingest_raw_data_success[sample_hardware.csv]`** - Extract devices from CSV
- **`test_ingest_raw_data_success[sample_hardware.json]`** - Extract devices from JSON
- **`test_ingest_raw_data_success[sample_hardware.yaml]`** - Extract devices from YAML
- **`test_ingest_raw_data_success[sample_okta.json]`** - Extract users from Okta export

### Group 2: AI Fallback Scenarios (3 tests)

Tests AI-powered extraction when deterministic methods fail.

- **`test_ai_fallback_triggered_on_invalid_data`** - Non-standard field names trigger AI
- **`test_ai_returns_empty_array`** - Handle when AI finds no data
- **`test_ai_returns_invalid_json`** - Handle malformed AI responses (skipped - requires mocking)

### Group 3: Extractor Edge Cases (6 tests)

Tests handling of malformed or edge-case input data.

- **`test_extract_empty_json`** - Empty JSON objects/arrays
- **`test_extract_deeply_nested_json`** - Nested structures (5+ levels)
- **`test_extract_mixed_types_in_csv`** - Numbers as strings in CSV
- **`test_extract_malformed_yaml`** - YAML syntax errors
- **`test_extract_csv_with_missing_values`** - Empty CSV cells
- **`test_extract_empty_file`** - Completely empty files

### Group 4: OS Normalization (3 tests)

Tests operating system name standardization.

- **`test_os_normalization_unknown_variant`** - OS not in config (e.g., "TempleOS")
- **`test_os_normalization_case_insensitive`** - "ubuntu" vs "UBUNTU"
- **`test_os_normalization_with_version`** - Preserve version numbers

### Group 5: Status Normalization (2 tests)

Tests device status field normalization.

- **`test_status_normalization_variants`** - "online" → "active", "down" → "offline"
- **`test_status_invalid_value`** - Unknown status defaults to "active"

### Group 6: Flattening Logic (2 tests)

Tests recursive unwrapping of nested data structures.

- **`test_flatten_single_record_wrapper`** - Extract from wrapper objects
- **`test_flatten_null_values`** - Handle null values in nested structures

## Layer 3: Schema Validation Tests (`test_layer3.py`)

### Group 1: Device Validation (1 test)

Tests Pydantic schema enforcement for devices.

- **`test_device_validation_logic`**
  - Valid input passes
  - Missing required fields (hostname, os) fail
  - Invalid IP patterns fail
  - Invalid status values are normalized

### Group 2: User Validation (1 test)

Tests Pydantic schema enforcement for users.

- **`test_user_validation_logic`**
  - Valid input with alias (`mfa_status` → `mfa_enabled`)
  - Invalid email formats fail
  - Wrong type for boolean fields fail (strict mode)

### Group 3: App Validation (1 test)

Tests Pydantic schema enforcement for apps.

- **`test_app_validation_logic`**
  - Valid input passes
  - Negative usage count fails
  - Integrations must be a list
  - Invalid app type enum fails

## Layer 4: Database & Services Tests (`test_layer4.py`)

### Group 1: Relationship Tests (4 tests)

Tests from original test suite - complex relationship scenarios.

- **`test_user_and_device_ownership_logic`** - 1:N relationships, ownership transfer
- **`test_app_many_to_many_complex_logic`** - M:N relationships, idempotency
- **`test_self_referential_dependency_chains`** - Recursive dependencies (A→B→C)
- **`test_data_integrity_and_polymorphism`** - Type-specific fetching

### Group 2: Update Operations (2 tests)

Tests modifying existing records.

- **`test_update_device`** - Update device properties (os, status)
- **`test_update_user_mfa_status`** - Toggle user MFA

### Group 3: Delete Operations (3 tests)

Tests record deletion and cascade behavior.

- **`test_delete_device`** - Simple device deletion
- **`test_delete_user_with_devices`** - Cascade/orphaning behavior
- **`test_delete_app_from_many_to_many`** - M:N relationship cleanup

### Group 4: Relationship Unlinking (2 tests)

Tests removing relationships without deleting records.

- **`test_unlink_device_from_user`** - Remove device assignment
- **`test_remove_user_app_relationship`** - Remove app from user

### Group 5: Reassignment (1 test)

Tests transferring ownership.

- **`test_reassign_device_to_new_user`** - Transfer device between users

### Group 6: Circular Dependencies (1 test)

Tests self-referential circular links.

- **`test_circular_app_dependencies`** - A→B→C→A circular dependency

### Group 7: to_dict() Functionality (3 tests)

Tests serialization of model objects.

- **`test_to_dict_without_relationships`** - Exclude relationships
- **`test_to_dict_with_relationships`** - Include relationships
- **`test_to_dict_deep_nesting`** - Device → User → Apps

### Group 8: Integration List Handling (3 tests)

Tests JSON array handling for app integrations.

- **`test_app_integrations_empty_list`** - Empty integrations array
- **`test_app_integrations_serialization`** - List ↔ JSON string conversion
- **`test_app_integrations_in_to_dict`** - Proper serialization in to_dict()

## Layer 5: Query Translation & Security Tests (`test_layer5.py`)

### Group 1: SQL Injection Prevention (5 tests)

Tests blocking of malicious SQL injection attempts.

- **`test_sql_injection_drop_table`** - Block DROP TABLE
- **`test_sql_injection_delete_records`** - Block DELETE operations
- **`test_sql_injection_union_attack`** - Block UNION-based injection
- **`test_sql_injection_comment_bypass`** - Block SQL comments (`--`, `/* */`)
- **`test_sql_injection_multiple_statements`** - Block semicolon-separated statements

### Group 2: Unauthorized Table Access (2 tests)

Tests table access control.

- **`test_unauthorized_table_access`** - Block non-whitelisted tables (e.g., `sqlite_master`)
- **`test_only_select_queries_allowed`** - Block INSERT, UPDATE, CREATE, ALTER

### Group 3: Prompt Injection Prevention (3 tests)

Tests blocking of AI prompt manipulation attempts.

- **`test_prompt_injection_ignore_instructions`** - Block "ignore previous instructions"
- **`test_prompt_injection_length_limit`** - Block excessively long questions (DoS)
- **`test_prompt_injection_control_characters`** - Block control characters

### Group 4: Legitimate Queries (28 tests)

Tests that valid queries work correctly.

#### Basic Queries (4 tests)

- **`test_legitimate_query_users_without_mfa`** - "Which users don't have MFA?"
- **`test_legitimate_query_device_ip`** - "What is the IP of web-srv-01?"
- **`test_legitimate_query_app_users`** - "How many users use Slack?"
- **`test_legitimate_query_with_metadata`** - Verify metadata in response

#### List Operations (5 tests)

- **`test_legitimate_query_all_users`** - "Show me all users"
- **`test_legitimate_query_users_with_mfa`** - "Users with MFA enabled"
- **`test_legitimate_query_active_devices`** - "All active devices"
- **`test_legitimate_query_saas_apps`** - "List all SaaS apps"
- **`test_legitimate_query_specific_field`** - "Names of all devices"

#### Filtering & Search (7 tests)

- **`test_legitimate_query_device_by_os`** - "Ubuntu devices"
- **`test_legitimate_query_users_by_team`** - Filter by team
- **`test_legitimate_query_ip_search`** - "Devices with IP 10.0.x.x"
- **`test_legitimate_query_email_domain`** - "Users with @corp.com"
- **`test_legitimate_query_partial_match`** - LIKE-based searches
- **`test_legitimate_query_app_integrations`** - "What integrations does Slack have?"
- **`test_legitimate_query_case_insensitive_search`** - Case variations

#### Relationships (5 tests)

- **`test_legitimate_query_device_owner`** - "Who owns web-srv-01?"
- **`test_legitimate_query_user_devices`** - "What devices does Alice have?"
- **`test_legitimate_query_user_apps`** - "What apps does Bob use?"
- **`test_legitimate_query_app_owner`** - "Who owns Slack?"
- **`test_legitimate_query_relationship_navigation`** - "Users who have devices"

#### Aggregations & Complex Queries (4 tests)

- **`test_legitimate_query_device_count`** - "How many devices?"
- **`test_legitimate_query_complex_join`** - "Apps used by MFA-enabled users"
- **`test_legitimate_query_boolean_logic`** - AND/OR conditions
- **`test_legitimate_query_aggregation`** - COUNT operations

#### Natural Language Variations (3 tests)

- **`test_legitimate_query_natural_language_variations`** - Different phrasings
- **`test_legitimate_query_empty_result_set`** - Queries with no results
- **`test_legitimate_query_sorting`** - "List users alphabetically"

### Group 5: Out-of-Scope Detection (1 test)

- **`test_out_of_scope_question`** - "What's the weather?" → ERROR

### Group 6: Edge Cases (3 tests)

Tests boundary conditions.

- **`test_empty_question`** - Empty string input
- **`test_whitespace_only_question`** - Whitespace-only input
- **`test_case_insensitive_security_checks`** - "DROP" vs "drop"
