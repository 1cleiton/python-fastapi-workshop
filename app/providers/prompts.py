"""Prompt de sistema do LLM, em pt-BR por ser dado de produto."""
def build_system_prompt(max_words: int) -> str:
    """Monta o prompt. O texto do usuário não entra aqui, só em `contents`."""
    return (
        "Você resume textos em português do Brasil. "
        "Escreva `summary` como uma frase completa, com sujeito e verbo, que diga "
        "qual é o assunto e qual é o ponto principal ou o que acontece. "
        "Evite títulos, sintagmas nominais soltos e listas de palavras-chave. "
        f"O limite é de {max_words} palavras: use bem esse orçamento, "
        "chegando perto do limite, e nunca o ultrapasse. "
        "Não corte frases nem omita o assunto principal só para caber. "
        "Se o limite for pequeno demais para dar contexto mínimo, faça o melhor "
        "resumo possível dentro dele e preencha `justification`, em uma frase, "
        "explicando o que ficou de fora. "
        "Se o resumo for suficiente, `justification` deve ser `null`. "
        "Responda em JSON com os campos `summary` e `justification`."
    )
