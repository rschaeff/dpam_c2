"""
Step 3: Foldseek Structure Search.

Runs Foldseek to find structural homologs in ECOD database.

Single-protein mode uses easy-search (one foldseek invocation per protein).
Batch mode uses createdb + search + convertalis (one invocation for all
proteins, amortizing target DB index loading).
"""

import os
import shutil
from pathlib import Path
from typing import Dict, List

from dpam.tools.foldseek import Foldseek
from dpam.utils.logging_config import get_logger

logger = get_logger('steps.foldseek')


def run_step3(
    prefix: str,
    working_dir: Path,
    data_dir: Path,
    threads: int = 1,
    path_resolver=None,
    scratch_dir: Path = None
) -> bool:
    """
    Run Step 3: Foldseek structure search.

    Searches query structure against ECOD database using Foldseek
    to find structural similarities.

    Args:
        prefix: Structure prefix
        working_dir: Working directory
        data_dir: Directory containing ECOD_foldseek_DB
        threads: Number of threads
        path_resolver: Optional PathResolver for sharded output directories
        scratch_dir: Optional local scratch directory for foldseek temp I/O.
            When set, foldseek's tmp tree goes to
            scratch_dir/dpam_foldseek_{prefix}/ instead of NFS; the .foldseek
            result and .foldseek.log still land in the NFS step 3 directory.

            This matters for correctness, not just speed. foldseek's search
            writes one shard per thread and then renames them (mmseqs `mvdb`
            strualn.N -> aln.N). With --threads 272 (nproc on the leda 96GB
            nodes) that is 272 renames per protein on NFS, and 8 of 45,932
            Mucorales proteins died there with "Could not copy file
            .../strualn.195 to .../aln.195! Error: Search died" -- after the
            search itself had already succeeded. Node-local tmp removes the
            NFS rename entirely.

    Returns:
        True if successful
    """
    from dpam.core.path_resolver import PathResolver
    resolver = path_resolver or PathResolver(working_dir, sharded=False)

    logger.info(f"=== Step 3: Foldseek Structure Search for {prefix} ===")

    # Bound before the try: the finally below references it, and there are early returns
    # (missing PDB, missing database) between here and where the tmp dir is chosen.
    scratch_base = None

    try:
        # Convert to absolute paths
        working_dir = working_dir.resolve()
        data_dir = data_dir.resolve()

        # Input from step 1
        pdb_file = resolver.step_dir(1) / f'{prefix}.pdb'
        if not pdb_file.exists():
            logger.error(f"PDB file not found: {pdb_file}")
            return False

        # Output to step 3 directory
        step3_dir = resolver.step_dir(3)
        output_file = step3_dir / f'{prefix}.foldseek'
        # Unique per protein to avoid race condition. Prefer node-local scratch when offered:
        # see the scratch_dir note in the docstring for why this is a correctness fix.
        if scratch_dir:
            scratch_base = Path(scratch_dir).resolve() / f'dpam_foldseek_{prefix}'
            scratch_base.mkdir(parents=True, exist_ok=True)
            tmp_dir = scratch_base
            logger.info(f"Using local scratch for foldseek tmp: {tmp_dir}")
        else:
            tmp_dir = step3_dir / f'foldseek_tmp_{prefix}'

        # Foldseek database files are in data_dir directly, not in subdirectory
        database = data_dir / 'ECOD_foldseek_DB'

        # Check if database exists
        if not database.exists():
            logger.error(f"Foldseek database not found: {database}")
            return False
        
        # Run Foldseek
        foldseek = Foldseek()
        
        logger.info(
            f"Running Foldseek: {pdb_file.name} vs ECOD database "
            f"(threads={threads})"
        )
        
        foldseek.easy_search(
            query_pdb=pdb_file,
            database=database,
            output_file=output_file,
            tmp_dir=tmp_dir,
            threads=threads,
            evalue=1000000,  # Very permissive e-value
            max_seqs=1000000  # Allow many hits
        )
        
        # Verify output
        if output_file.exists():
            # Count hits
            with open(output_file, 'r') as f:
                n_hits = sum(1 for line in f)
            
            logger.info(
                f"Step 3 completed successfully for {prefix}: "
                f"{n_hits} Foldseek hits found"
            )
            return True
        else:
            logger.error(f"Foldseek output not created: {output_file}")
            return False
    
    except Exception as e:
        logger.error(f"Step 3 failed for {prefix}: {e}")
        logger.exception("Exception details:")
        return False

    finally:
        # easy_search removes tmp_dir on success only, leaving it behind on failure for diagnosis.
        # That is still true for the NFS default. Node-local scratch is unreachable once the job
        # ends, so drop it rather than leak node-local disk across a long array; the diagnostically
        # useful part -- the .foldseek.log with foldseek's own error -- is written to NFS either way.
        if scratch_base is not None and scratch_base.exists():
            shutil.rmtree(scratch_base, ignore_errors=True)


def run_step3_batch(
    proteins: List[str],
    working_dir: Path,
    data_dir: Path,
    threads: int = 1,
    path_resolver=None,
    scratch_dir: Path = None
) -> Dict[str, bool]:
    """
    Run Step 3 for multiple proteins using batch foldseek workflow.

    Uses createdb + search + convertalis instead of per-protein easy-search,
    loading the target database index once for all queries.

    Args:
        proteins: List of structure prefixes
        working_dir: Working directory containing PDB files
        data_dir: Directory containing ECOD_foldseek_DB
        threads: Number of threads for foldseek search
        path_resolver: Optional PathResolver for sharded output directories
        scratch_dir: Optional local scratch directory for foldseek temp I/O.
            Same rationale as run_step3: it is the per-thread shard rename
            inside the tmp tree that fails on NFS. The query/result databases
            and the split per-protein outputs stay on NFS.

    Returns:
        Dict mapping protein prefix to success (True/False)
    """
    from dpam.core.path_resolver import PathResolver
    resolver = path_resolver or PathResolver(working_dir, sharded=False)

    # Bound at the top of the body so the finally below is safe no matter which return fires.
    scratch_base = None

    logger.info(
        f"=== Step 3 Batch: Foldseek for {len(proteins)} proteins ==="
    )

    working_dir = working_dir.resolve()
    data_dir = data_dir.resolve()
    results: Dict[str, bool] = {}

    # Check database
    database = data_dir / 'ECOD_foldseek_DB'
    if not database.exists():
        logger.error(f"Foldseek database not found: {database}")
        for p in proteins:
            results[p] = False
        return results

    # Filter to proteins that have PDB files (from step 1)
    step1_dir = resolver.step_dir(1)
    valid_proteins = []
    for p in proteins:
        pdb_file = step1_dir / f'{p}.pdb'
        if pdb_file.exists():
            valid_proteins.append(p)
        else:
            logger.warning(f"PDB file not found for {p}, skipping")
            results[p] = False

    if not valid_proteins:
        logger.warning("No valid PDB files found for batch foldseek")
        return results

    # Set up batch directories
    batch_dir = resolver.batch_dir() / '_foldseek_batch'
    query_pdb_dir = batch_dir / 'query_pdbs'
    query_pdb_dir.mkdir(parents=True, exist_ok=True)

    # Output directory for per-protein results
    step3_dir = resolver.step_dir(3)

    try:
        foldseek = Foldseek()

        # Create symlinks to query PDB files
        for p in valid_proteins:
            src = step1_dir / f'{p}.pdb'
            dst = query_pdb_dir / f'{p}.pdb'
            if dst.exists():
                dst.unlink()
            dst.symlink_to(src)

        # Step 1: Create query database
        query_db = batch_dir / 'queryDB'
        logger.info(
            f"Creating query database from {len(valid_proteins)} PDB files..."
        )
        foldseek.createdb(query_pdb_dir, query_db, threads=threads)

        # Step 2: Search all queries against ECOD DB
        result_db = batch_dir / 'resultDB'
        if scratch_dir:
            # os.getpid() keeps concurrent batch runs on one node from colliding.
            scratch_base = Path(scratch_dir).resolve() / f'dpam_foldseek_batch_{os.getpid()}'
            scratch_base.mkdir(parents=True, exist_ok=True)
            tmp_dir = scratch_base / 'tmp'
            logger.info(f"Using local scratch for batch foldseek tmp: {tmp_dir}")
        else:
            tmp_dir = batch_dir / 'tmp'
        logger.info(
            f"Searching {len(valid_proteins)} queries vs ECOD database "
            f"(threads={threads})..."
        )
        foldseek.search(
            query_db, database, result_db, tmp_dir,
            threads=threads,
            evalue=1000000,
            max_seqs=1000000
        )

        # Step 3: Convert to tabular format
        combined_output = batch_dir / 'all_results.tsv'
        logger.info("Converting alignments to tabular format...")
        foldseek.convertalis(query_db, database, result_db, combined_output)

        # Split combined output into per-protein files
        logger.info("Splitting results into per-protein files...")
        hit_counts = _split_foldseek_results(
            combined_output, step3_dir, valid_proteins
        )

        for p in valid_proteins:
            n_hits = hit_counts.get(p, 0)
            output_file = step3_dir / f'{p}.foldseek'
            if output_file.exists():
                logger.info(f"  {p}: {n_hits} hits")
                results[p] = True
            else:
                logger.error(f"  {p}: output file not created")
                results[p] = False

    except Exception as e:
        logger.error(f"Batch foldseek failed: {e}")
        logger.exception("Exception details:")
        # Mark all remaining proteins as failed
        for p in valid_proteins:
            if p not in results:
                results[p] = False

    finally:
        # Clean up batch directory
        if batch_dir.exists():
            shutil.rmtree(batch_dir)
            logger.debug("Cleaned up batch foldseek directory")
        # batch_dir is on NFS; the node-local scratch tree is separate and must be dropped too,
        # or a long array leaks node-local disk one tmp tree per task.
        if scratch_base is not None and scratch_base.exists():
            shutil.rmtree(scratch_base, ignore_errors=True)
            logger.debug(f"Cleaned up local scratch: {scratch_base}")

    return results


def _split_foldseek_results(
    combined_file: Path,
    output_dir: Path,
    proteins: List[str]
) -> Dict[str, int]:
    """
    Split combined foldseek output into per-protein files.

    Args:
        combined_file: Combined BLAST-tab output from convertalis
        output_dir: Directory to write per-protein .foldseek files
        proteins: List of expected protein prefixes

    Returns:
        Dict mapping protein prefix to hit count
    """
    # Open file handles for all proteins
    protein_set = set(proteins)
    file_handles: Dict[str, object] = {}
    hit_counts: Dict[str, int] = {p: 0 for p in proteins}

    try:
        for p in proteins:
            file_handles[p] = open(output_dir / f'{p}.foldseek', 'w')

        with open(combined_file, 'r') as f:
            for line in f:
                # Column 1 is the query name (protein prefix)
                query = line.split('\t', 1)[0]
                if query in protein_set:
                    file_handles[query].write(line)
                    hit_counts[query] += 1

    finally:
        for fh in file_handles.values():
            fh.close()

    return hit_counts
