# SEDCoT configs, find SOTA in comment below. 
# SEDCoT configs can be run together, but if you want to run SOTA ones, they each have to be the only one
# in the CONFIGS dict!
CONFIGS = {
    "full": {
        "run_llm": True,
        "run_reduction": True,
        "test_selection": "both",
    },
    "llm_only": {
        "run_llm": True,
        "run_reduction": False,
        "test_selection": "both",
    },
    "klee_tests_only": {
        "run_llm": True,
        "run_reduction": True,
        "test_selection": "klee",
    },
    "llm_tests_only": {
        "run_llm": True,
        "run_reduction": True,
        "test_selection": "llm",
    },
}

# SOTA approaches

"""
    # Yang et al., "UniTrans".
    "unitrans": {
        "run_llm": True,
        "run_reduction": False,
        "test_selection": "llm",
    },
    # Ghandi et al., HRJR.
    "hrjr": {        
        "run_llm": True,
        "run_reduction": False,
        "test_selection": "llm",
    },
"""