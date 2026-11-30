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
        "Antes de escrever, identifique mentalmente os pontos principais do texto. "
        "Depois escreva `summary` dentro do limite, sem cortar frases. "
        "Sempre que algum ponto principal ficar de fora do resumo, preencha "
        "`justification`, em uma frase, citando brevemente o que ficou de fora. "
        "Use `null` em `justification` somente quando o resumo cobrir todos os "
        "pontos principais do texto. "
        "Responda em JSON com os campos `summary` e `justification`."
    )
