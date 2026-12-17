"""
Generators for DPAM's ECOD reference files.

The develop285 reference bundle was inherited from DPAM v1 without the code
that built it. This package re-derives that code; docs/REFERENCE_BUILD.md
records how each file is defined and how far each generator reproduces
develop285.

  simple    ECOD_length, ECOD_pdbmap, tgroup_length, ECOD_maps
  internal  H-group all-vs-all DALI -> ecod_internal/*.info,
            posi_weights/*.weight, ECOD_norms
"""
