# Progress: T-001-03 workflow-miner-core

## Status: Complete

## Completed
- [x] Research phase
- [x] Design phase
- [x] Structure phase
- [x] Plan phase
- [x] Step 1: Add willingness_to_pay to DomainCandidate
- [x] Step 2: Create internal pipeline models
- [x] Step 3: Implement LLM pipeline functions
- [x] Step 4: Unit tests for pipeline (13 tests)
- [x] Step 5: Implement source adapters
- [x] Step 6: Unit tests for adapters (14 tests)
- [x] Step 7: Implement WorkflowMiner orchestrator
- [x] Step 8: Update __init__.py and write integration tests (8 tests)
- [x] Step 9: Full test suite + lint (137 total pass, 0 lint errors in module)

## Deviations
- Dedup test initially had wrong side_effect ordering — Phase 1 batches all docs
  in one call (2 docs < batch_size 5), not one call per adapter. Fixed.

## Files Created/Modified
- Modified: `src/bte/core/models.py` (added willingness_to_pay to DomainCandidate)
- Created: `src/bte/modules/workflow_miner/models.py`
- Created: `src/bte/modules/workflow_miner/adapters.py`
- Created: `src/bte/modules/workflow_miner/pipeline.py`
- Created: `src/bte/modules/workflow_miner/miner.py`
- Modified: `src/bte/modules/workflow_miner/__init__.py`
- Created: `tests/test_miner_pipeline.py`
- Created: `tests/test_miner_adapters.py`
- Created: `tests/test_miner.py`
