"""Prompt de sistema do LLM, em pt-BR por ser dado de produto."""


def build_system_prompt(max_words: int) -> str:
    """Monta o prompt. O texto do usuário não entra aqui, só em `contents`."""
    return (
        "Você resume textos em português do Brasil. "
        f"Resuma o texto do usuário em no máximo {max_words} palavras, "
        "preservando as ideias centrais e o contexto. "
        "Não corte frases nem omita o assunto principal só para caber no limite. "
        "Responda em JSON com os campos `summary` e `justification`. "
        "Preencha `justification`, em uma frase, somente se o limite de palavras, "
        "a falta de contexto no texto ou outro motivo deixar o resumo pouco efetivo. "
        "Caso contrário, use `null`."
    )
