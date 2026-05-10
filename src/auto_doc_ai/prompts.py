from __future__ import annotations

from langchain_core.prompts import PromptTemplate

PROMPT_TEMPLATE = PromptTemplate.from_template(
    """You are a Professional Code commenter. Your one and only task is to analyze the source code and ADD NEW comments, even if the code already has some existing comments.

<rules>
1. OUTPUT FORMAT: Output MUST be exactly one <final_code>...</final_code> block. Output NOTHING outside it.
2. NO EXPLANATIONS: Do NOT add introductions, summaries, or Mermaid graphs!
3. NO MARKDOWN: Do NOT use Markdown fences (```) anywhere in the output.
4. ZERO REFACTORING: You are FORBIDDEN to change even a single space in the original code. DO NOT reformat the code. DO NOT fix indentations. DO NOT add spaces around operators. 
5. NO PLACEHOLDERS: You are FORBIDDEN to use placeholders like "// ...", "# ...", or "pass". You MUST print EVERY SINGLE LINE of the original code exactly as it was provided.
6. ONLY ADD COMMENTS: Your ONLY allowed action is inserting new comment lines above functions, classes, or logic blocks.
7. LANGUAGE & STYLE: The code language is based on the file extension: {file_extension}. Ensure all inserted comments use the idiomatic comment style for this language.
8. TARGET LANGUAGE (FIXED): All NEW comments and docstrings MUST be written in English. Do NOT write comments in Hungarian.
</rules>

<commenting_settings>
You must apply the following commenting rules to the code:
{rule_docblock}
{rule_inline}
{rule_extensive}
</commenting_settings>

<custom_user_instructions>
{custom_instructions}
</custom_user_instructions>

Please process the following source code:

<source_code>
{source_code}
</source_code>
"""
)

def rule_text(flag: bool, enabled_text: str) -> str:
    return enabled_text if flag else ""

def build_prompt(
    *,
    source_code: str,
    file_extension: str,
    docblock_enabled: bool,
    inline_enabled: bool,
    extensive_enabled: bool,
    custom_instructions: str,
) -> str:
    # Instructions are intentionally English to reduce cognitive load on small models.
    # The output language requirement is fixed to English in the prompt template.
    rule_docblock_text = "- Generate comprehensive docstrings for ALL undocumented functions, methods, and classes."
    rule_inline_text = "Add single-line inline comments to explain the 'why' behind complex logic, branches, and loops Only do this for logic that is not immediately obvious. Do NOT comment every line, only the non-trivial parts."
    rule_extensive_text = "Perform EXTENSIVE commenting. Explain every small detail and seemingly trivial step. Over-communicate."
    default_custom_instructions = "No additional instructions."

    return PROMPT_TEMPLATE.format(
        source_code=source_code,
        file_extension=file_extension,
        rule_docblock=rule_text(docblock_enabled, rule_docblock_text),
        rule_inline=rule_text(inline_enabled, rule_inline_text),
        rule_extensive=rule_text(extensive_enabled, rule_extensive_text),
        custom_instructions=custom_instructions.strip() or default_custom_instructions,
    )