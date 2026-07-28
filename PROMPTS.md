# Prompt Templates Index

This file collects the prompt templates used across the repository. Each entry includes the source location and the exact template text as defined in code.

---

## 1) COBOL → C translation (base)
- **Location:** `translations/translate/llm_trans.py` (`PROMPT_TEMPLATE`)
- **Reviewer note:** The prompt to create the initial C translation based on the COBOL code. This is the base translation for all SEDCoT configurations

````text
Translate the following COBOL code into equivalent C implementation.
Please completely preserve the logic of the code.
Provide only the C code, without additional commentary.

```cobol
{code}
```
````

---

## 2) COBOL → C translation (with IO guidance)
- **Location:** `translations/translate/llm_trans.py` (`PROMPT_TEMPLATE_WITH_IO`)
- **Reviewer note:** The base translation prompt that is being used to follow the UniTrans or HRJR workflow which both use I/O guidance in their first translations.

````text
Translate the following COBOL code into equivalent C implementation.
Please make sure that the code passes all of the test cases below. 
Please completely preserve the logic of the code.
Provide only the C code, without additional commentary.

```cobol
{code}

```
Test cases, with inputs as Python byte strings: 
{io}
````

---

## 3) LLM test case generation
- **Location:** `translations/translate/gen_llm_test_cases.py` (inline `prompt` in `generate_cases`)
- **Reviewer note:** The prompt to generate LLM test cases. There is no restriction on the amount of test cases to make sure that a fixed number will not cause a lower test coverage. Only in very rare cases, this caused the LLM to produce a very large amount of test cases.

````text
Act as a COBOL and testing expert.
Generate test cases achieving full branch & line coverage.
Return ONLY a JSON array of objects with field "input" as stdin (lines separated by '\n').

```cobol
{code}
```
````

---

## 4) LLM refactoring of transpiled C
- **Location:** `translations/translate/llm_refac.py` (`PROMPT_TEMPLATE`)
- **Reviewer note:** With this prompt, we tested whether LLMs are capable of refactoring the unreadable GnuCOBOL keeping the code semantically equivalent. This prompt is run once with the GnuCOBOL C code and its headers.

````text
Please refactor the given C code. I want you to simplify the code as much as possible while keeping it semantically equivalent.
You should focus on intuitive variable and function naming, low nesting depth and short functions.
Please remove all the GnuCOBOL related code including the working storage simulation, native COBOL mocking functions etc.
Provide only the C code without any additional commentary.

I will also provide the header files:

```c
{c}
```
```c
{ch}
```
```c
{clh}
```
````

---

## 5) UniTrans repair prompt
- **Location:** `translations/translate/repair.py` (`unitrans_repair_prompt`)
- **Reviewer note:** This is the standardized prompt to simulate the UniTrans approach. It is either instructing the LLM to fix compilation errors or broken test cases.

````text
Given buggy C code:

C
```c
{code}
```

Given Test Case  (inputs as Python byte strings):
{failing_txt}

{errors_or_empty}

{fix_instruction}

Return only C code.
````

Notes:
- `errors_or_empty` is empty when no compile errors are present; otherwise it is `Error message: {errors.strip()}`.
- `fix_instruction` is one of:
  - `Fix the buggy C code so that it passes the given test case.`
  - `Fix the buggy C code according to the given error message`

---

## 6) HRJR repair prompt
- **Location:** `translations/translate/repair.py` (`hrjr_repair_prompt`)
- **Reviewer note:** This prompt is simulating the "Logic Refinement Module" of the HRJR approach. It is adapted to C, but follows the exact same structure.

````text
Refine and rewrite the following C Code based on the
following guidelines and satisfy the following sample
test cases without hardcoding inputs.

SAMPLE TEST CASES (inputs as Python byte strings):
{test_case}

GUIDELINES / FAILING TEST CASES (inputs as Python byte strings):
{failing_txt_or_errors}

C CODE
```c
{code}
```

Return only C code.
````

Notes:
- `failing_txt_or_errors` is either a failing test-case summary or the GCC error text.

---

## 7) HRJR readability prompt
- **Location:** `translations/translate/repair.py` (`hrjr_readability_prompt`)
- **Reviewer note:** The HRJR approach also consists of a "Readability Refinement Module" whose prompt we simulate in here, but just for C and a simple guideline, since our focus is not readability. This prompt is run on the code returned after the first run of the "Logic Refinement Module".

````text
Can you give suggestions to
improve readability of the following C code based on
abstraction, modularization, unnecessary code, logical
segmentation, complexity, comments, naming convention,
testability and alignment of the following code. Give
suggestions for each feature separately first. Do not
fix the code , just provide suggestions.

C CODE
```c
{code}
```

SAMPLE TEST CASES (inputs as Python byte strings):
{test_case}

GUIDELINES:
- Choose intuitively understandable variable names

Now fix the code based on the above guidelines.

Return only C code.
````

---

## 8) Compile-fix prompt
- **Location:** `translations/translate/repair.py` (`prompt_compile_fix`)
- **Reviewer note:** This is SEDCoT's prompt to fix compilation failures, containing the GCC error message. It is invoked when the base translation is not working in the beginning or when the reduction is breaking the compiling code.

````text
The following C program fails to compile with GCC. Fix **only** the
compiler errors while preserving the logic. Return pure C code only.

```c
{code}
```

GCC says:
```
{errors.strip()}
```
````

---

## 9) Simple test-fix prompt
- **Location:** `translations/translate/repair.py` (`prompt_test_fix_simple`)
- **Reviewer note:** The basic test fix prompt. Invoked during the different repair rounds (before the delta debugging step). It contains the buggy C code, the original COBOL code and the failing test cases as Python bytestrings to make the non-printable characters generated by KLEE visible. It also contains a generic hint to consider differences in the input handling of the COBOL program and formatting differences.

````text
Act as a C programming expert and as a COBOL migration expert.            

Below you find a C program that is a translation of the COBOL program I also attached. The translation compiles, but 
does not pass the test cases derived from the COBOL program. Please analyze line by line for the C program why it does not pass the
test cases and fix the C program.
                     
Give me a fixed C translation of the COBOL code that passes all the test cases and matches the output exactly.

Please also consider different input handlings of the COBOL program and additional zeros or whitespaces introduced by the COBOL program.

C
```c
{code}
```

COBOL
```cobol
{cobol}
```

Failing Cases
{failing_txt}

Return only C code.
````

---

## 10) Targeted test-fix prompt
- **Location:** `translations/translate/repair.py` (`prompt_test_fix`)
- **Reviewer note:** This is the prompt used after some specific failure causes were identified using delta debugging: Either regarding known semantic mismatches regarding C and COBOL or formatting errors, this prompt is adapted dynamically to give the LLM more guidance.

````text
Act as a C programming expert.
                   
Below you find a C program that is a translation of a COBOL program. The code compiles, but 
does not pass the test cases below. Please analyze line by line for the C program why it does not pass the
test cases and fix the C program.

Always `#include` every standard header you use.
                     
{dyn}

```c
{code}
```

Below are failing test cases, inputs as Python byte strings.
{failing_txt}

Return only C code.
````

Notes:
- `{dyn}` is a dynamically constructed guidance block (formatting + logic constraints).
Dyn block variations:
- If no flags are set: `(No special constraints - just make the tests pass.)`
- Formatting guidance header: `Please include the following changes regarding formatting:`
- Logic guidance header: `Please include the following changes regarding logic:`
- Formatting line (extra spaces): `Remove surplus spaces from the produced output` or `Add surplus spaces to the produced output as specified in the attached test case`
- Formatting line (leading zeros): `Strip leading zeros from numeric outputs` or `Add leading zeros to numeric outputs as specified in the attached test case`
- Formatting line (decimal): `The output needs to be an integer.` or `The output needs to be a floating point number.`
- Logic line (blank input): `Initialise every user-modifiable string to a default and make sure that the code continues as if there was an input - this mimics COBOL behaviour.`
- Logic line (unsafe input): `Replace unsafe reads with width‑bounded, safe functions (e.g. fgets, scanf with length) so inputs like 0x03 or spaces are handled gracefully.`

---

## 11) LLM readability scoring (ablation)
- **Location:** `ablation/run_llm_eval.py` (`llm_eval`)
- **Reviewer note:** To enrich the readability evaluation, we created a dedicated LLM evaluator to score code translations on a five-point Likert scale using a different model. It contains a common definition of code readability (1), and six criteria (3), also used in other LLM-based code readability evaluators (2). The prompt structure follows the most human-aligned configuration according to (2) closely:

````text
You are a software engineering student evaluating C code readability.

In research, code readability is defined as the judgment about how easy a block of code is to understand.
You should explicitly use the following criteria for your evaluation:

- Code Structure: Logical separation of functionality vs. tangled code
- Nesting: Flat, linear code vs. deeply nested blocks
- Understandable Goal: Clear task or function vs. ambiguous purpose
- Code Length: Concise and readable vs. unnecessarily long code
- Inline Actions: One action per line vs. multiple actions in the same line
- Reading Flow: Natural, top-to-bottom logic vs. disorganized flow

Return the result on a five-point Likert scale, where 1 indicates very poor readability and 5 indicates excellent readability.
Respond ONLY with JSON: {"score": "1-5", "reasoning": "explicit justification, max 450 chars"}

```c
{code}
```
````

---------------
 1. [text](https://web.eecs.umich.edu/~weimerw/p/weimer-tse2010-readability-preprint.pdf)
 2. [text](https://arxiv.org/pdf/2510.16579)
 3. [text](https://arxiv.org/pdf/2407.03790)
