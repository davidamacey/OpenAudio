# OpenAudio Implementation Verification Prompt

Copy this entire prompt into a new Claude Code session in the `/mnt/nvm/repos/OpenAudio` directory to verify and complete the implementation.

---

## Verification & Completion Prompt

```
I need you to verify and complete the OpenAudio project implementation. The project structure has been created by parallel agents and now needs verification, gap analysis, and completion of any missing pieces.

## Your Tasks

### Phase 1: Initial Verification
1. **File Count Verification**: Count all created files and compare against the plan
   - Backend Python files: should be 50+
   - Frontend Svelte files: should be 20+
   - Frontend TypeScript files: should be 15+
   - Docker/config files: should be 10+
   - Shell scripts: should be 6+

2. **Structure Verification**: Verify all directories exist and are populated
   ```
   backend/app/{api/v1,core,db/models,services,ml/models,storage,schemas}
   backend/workers
   frontend/src/{routes,lib/{api,stores,utils,types},components}
   scripts
   database
   docs
   ```

3. **Key File Content Check**: Read and verify these critical files have proper implementations (not just placeholders):
   - backend/app/main.py (FastAPI app setup)
   - backend/app/core/config.py (Settings with all env vars)
   - backend/app/db/models/collection.py (SQLAlchemy model)
   - backend/app/services/opensearch_service.py (OpenSearch with knn_vector)
   - backend/app/ml/pyannote_v4.py (PyAnnote v4 wrapper with overlap detection)
   - frontend/src/routes/collections/[id]/+page.svelte (Collection workspace)
   - frontend/src/components/waveform/MultiTrackEditor.svelte (WaveSurfer integration)
   - docker-compose.yml (All 12 services defined)

### Phase 2: Gap Analysis
Launch parallel agents to thoroughly check each area:

**Agent 1 - Backend API Verification**:
- Verify all API endpoints from the plan exist in backend/app/api/v1/
- Check that each endpoint has proper request/response schemas
- Verify database models match the schema in the plan
- Check for any missing imports or incomplete implementations
- List any TODO comments or placeholder code

**Agent 2 - Frontend Component Verification**:
- Verify all Svelte components exist and have actual implementations
- Check that stores use proper Svelte 5 runes ($state, $derived, $effect)
- Verify API client functions match backend endpoints
- Check for any missing type definitions
- Verify WaveSurfer.js integration is complete

**Agent 3 - ML/Worker Verification**:
- Verify all ML model wrappers have actual implementations
- Check pyannote_v4.py has overlap detection
- Verify Celery task routing matches the plan (gpu, cpu, embedding, export queues)
- Check that all services have proper dependency injection

**Agent 4 - Docker/DevOps Verification**:
- Verify docker-compose.yml has all 12 services
- Check port allocations match plan (54XX range)
- Verify all shell scripts are executable and have proper logic
- Check .pre-commit-config.yaml has all hooks

### Phase 3: Edge Case Analysis
For each verified area, identify potential issues:

1. **API Edge Cases**:
   - File upload size limits
   - Concurrent request handling
   - Error responses for missing resources
   - Pagination for large collections

2. **Frontend Edge Cases**:
   - Empty collection state
   - Loading states for long operations
   - Error handling for failed API calls
   - Responsive design breakpoints

3. **ML Pipeline Edge Cases**:
   - VRAM exhaustion handling
   - Long audio file chunking
   - Invalid audio format handling
   - Model loading failures

4. **Data Storage Edge Cases**:
   - Large file storage limits
   - OpenSearch index creation failures
   - PostgreSQL connection pool exhaustion

### Phase 4: Completion
For any missing or incomplete implementations found:

1. Create a detailed task list of what needs to be completed
2. Prioritize by: critical (blocks startup) > important (core features) > nice-to-have
3. Fix critical issues first
4. Document any remaining TODOs

### Phase 5: Final Verification
1. Run syntax checks:
   - Python: `python -m py_compile backend/app/main.py`
   - TypeScript: Check if `npm run check` would pass
   - YAML: Validate docker-compose.yml structure

2. Create a verification report with:
   - Total files created per category
   - Percentage completion per area
   - List of any remaining gaps
   - Recommended next steps

## Reference Files
The implementation plan is at: docs/implementation-plan.md

For patterns and reference, check:
- /mnt/nvm/repos/transcribe-app/backend/ (OpenTranscribe backend patterns)
- /mnt/nvm/repos/transcribe-app/frontend/ (OpenTranscribe frontend patterns)
- /mnt/nvm/repos/audioghost-ai/ (Original AudioGhost for SAM Audio patterns)

## Output Format
After completing all phases, provide:

1. **Summary Table**:
   | Area | Files Expected | Files Found | Completeness | Critical Issues |
   |------|---------------|-------------|--------------|-----------------|
   | Backend API | X | Y | Z% | list |
   | Backend ML | X | Y | Z% | list |
   | Frontend | X | Y | Z% | list |
   | Docker | X | Y | Z% | list |
   | Scripts | X | Y | Z% | list |

2. **Critical Issues List** (if any):
   - Issue description
   - File affected
   - Recommended fix

3. **Completion Recommendation**:
   - Can the project be committed as-is?
   - What must be fixed before commit?
   - What can be fixed in subsequent PRs?

## Important Notes
- Do NOT skip any verification step
- Actually READ file contents, don't just check existence
- Look for placeholder comments like "TODO", "FIXME", "implement this"
- Check for import errors and missing dependencies
- Verify proper error handling exists
- Ensure no hardcoded secrets or credentials

Execute this verification thoroughly. The goal is to have a complete, functional project structure ready for the next phase of development.
```

---

## Quick Start Commands

After verification is complete, run these to finalize:

```bash
# Make scripts executable
chmod +x openaudio.sh setup-openaudio.sh scripts/*.sh

# Stage all files
git add -A

# Check what will be committed
git status

# Commit with comprehensive message
git commit -m "feat: Initial OpenAudio project structure

- Docker Compose orchestration with 12 services (PostgreSQL, Redis, OpenSearch, MinIO, Celery workers)
- FastAPI backend with speaker diarization (pyannote v4), sound event detection (YAMNet), audio separation (Demucs, SAM Audio)
- SvelteKit 2 frontend with multi-track waveform editor, speaker/event timelines
- OpenSearch integration for speaker embedding search
- MinIO object storage for audio files
- Celery workers for GPU/CPU task distribution
- Management scripts for easy deployment

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>"

# Push to GitHub
git push origin main
```

## Re-running Specific Agents

If verification finds major gaps in a specific area, you can relaunch that agent:

### Re-run Backend Agent
```
Launch a general-purpose agent with this prompt:

Complete the OpenAudio FastAPI backend implementation. Reference docs/implementation-plan.md for requirements.

Files to verify/complete in backend/:
- All API endpoints in app/api/v1/
- All database models in app/db/models/
- All services in app/services/
- All ML wrappers in app/ml/
- All Celery tasks in workers/

Ensure each file has actual implementations, not just stubs. Reference /mnt/nvm/repos/transcribe-app/backend/ for patterns.
```

### Re-run Frontend Agent
```
Launch a general-purpose agent with this prompt:

Complete the OpenAudio SvelteKit frontend implementation. Reference docs/implementation-plan.md for requirements.

Files to verify/complete in frontend/:
- All routes in src/routes/
- All stores in src/lib/stores/
- All components in src/components/
- All API functions in src/lib/api/
- All types in src/lib/types/

Ensure Svelte 5 runes ($state, $derived, $effect) are used. Include WaveSurfer.js for waveforms.
```

### Re-run Docker Agent
```
Launch a general-purpose agent with this prompt:

Complete the OpenAudio Docker and infrastructure configuration. Reference docs/implementation-plan.md for requirements.

Files to verify/complete:
- docker-compose.yml (12 services)
- docker-compose.override.yml (dev)
- docker-compose.prod.yml (production)
- docker-compose.gpu.yml (GPU workers)
- database/init_db.sql (full schema)
- scripts/*.sh (all management scripts)

Use ports 54XX to avoid conflicts with OpenTranscribe (51XX).
```
