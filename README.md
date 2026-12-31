# Radar de Concursos

Site estático, publicado no GitHub Pages, que reúne concursos públicos do Brasil e concursos com
prêmio em dinheiro, daqui e de fora. Os filtros, os concursos salvos e as notificações ficam só no navegador de quem usa.

## Como publicar (uma vez só)

1. No GitHub, abra **Settings → Pages** e, em **Source**, escolha **GitHub Actions**.
2. Abra **Actions → Atualizar e publicar → Run workflow**.

Com **Deploy from a branch** o site também funciona, mas o endereço ganha `/site/` no final e cada
atualização é publicada duas vezes.

O endereço do site aparece no fim da execução. Depois disso a base se atualiza sozinha três vezes por
dia (6h17, 12h17 e 18h17, horário de Brasília; o GitHub pode atrasar alguns minutos).

## O que o site faz

- **Busca:** procura em órgão, título, cargos, cidade e estado. Ignora acento e plural, entende siglas
  ("PM", "TJSP") e termos relacionados ("polícia" também acha delegado; "saúde", enfermeiro e médico). Se os
  filtros esconderem resultados, a página avisa e mostra todos com um clique. As palavras relacionadas ficam em
  `site/busca.js`.
- **Filtros:** tipo, situação das inscrições, estado, escolaridade, órgão, cargo, salário mínimo, taxa
  máxima, número de vagas, idade, início e fim das inscrições.
- **Idade mínima e máxima:** aparecem quando a notícia ou o edital informa. Quando o limite parece valer só
  para alguns cargos, o cartão avisa e o filtro não esconde o concurso.
- **Lista ou grade:** dois modos de ver os resultados. A escolha fica guardada no navegador.
- **Tema claro ou escuro:** segue o do sistema até você escolher um no botão ao lado do sino.
- **Salvar filtro:** guarda o filtro no navegador. Ele volta aplicado na próxima visita e é o que define
  as notificações.
- **Sino:** mostra os concursos dos últimos 30 dias, ainda não encerrados, que combinam com o filtro
  salvo. Abrir o concurso ou clicar em ✓ marca como lido e tira da lista.
- **Concursos salvos:** a estrela de cada concurso guarda o que mais interessa, e o botão de estrela no topo
  abre só os salvos, sem aplicar o filtro. Eles acompanham as mudanças de prazo, continuam salvos quando o
  edital de um previsto é publicado e não somem quando a base descarta o concurso.
- **Histórico:** concursos encerrados ficam por um ano.
- **Previstos:** concursos anunciados ou autorizados, ainda sem edital, com a manchete e a data da última
  notícia. Saem da lista depois de um ano sem notícia. Quando o edital é publicado, o concurso gera uma
  notificação nova. Para não vê-los, desmarque "Previstas" no filtro.
- **Provas e gabaritos anteriores:** botão recolhido em cada concurso público. Mostra provas do mesmo órgão,
  com os cargos do concurso primeiro, e provas parecidas (mesmo cargo em outros órgãos, de preferência no
  mesmo estado).

## De onde vêm os dados

| Fonte | O que traz |
| --- | --- |
| [PCI Concursos](https://www.pciconcursos.com.br/concursos/) | Concursos públicos abertos |
| [JC Concursos](https://jcconcursos.com.br/concursos/inscricoes-abertas) | Concursos públicos abertos, previstos e encerrados no último ano |
| [PNCP](https://pncp.gov.br/app/editais) | Concursos com prêmio promovidos por órgãos públicos (API oficial) |
| [Devpost](https://devpost.com/hackathons) | Hackathons com prêmio em dinheiro |
| [Contest Watchers](https://www.contestwatchers.com/) | Foto, arte, design, vídeo e arquitetura |
| [Reedsy](https://reedsy.com/resources/writing-contests/) | Concursos literários em inglês |

O coletor respeita o `robots.txt` de cada site, faz no máximo uma requisição por segundo em cada um e
não baixa de novo o que já leu. A idade também é procurada no edital em PDF, quando o concurso está aberto
e a página do JC Concursos aponta um único edital de abertura. Quando a fonte não informa um campo (a taxa, por exemplo), o site mostra
"não informado". O mesmo concurso encontrado em mais de uma fonte aparece uma vez só.

### Provas anteriores

- **JC Concursos:** link direto para o PDF da prova e do gabarito. O acervo é antigo (quase todo de 2008 a 2015) e
  não diz de qual cidade é a prova de prefeitura, por isso aparece só entre as parecidas.
- **PCI Concursos:** acervo maior e atual, mas o site só libera os PDFs depois de uma verificação contra
  robôs. O coletor não contorna essa verificação: o link abre a página da prova, onde você baixa os arquivos.

A busca é feita aos poucos, por até 25 minutos em cada atualização: primeiro os concursos abertos, depois os
previstos e por fim os encerrados. O índice do JC fica em `coletor/acervo_jc.json` e só muda quando você
roda `python -m coletor.provas` (cerca de 10 minutos).

Os dados são extraídos automaticamente e podem conter erros: confira sempre o edital oficial.

## Estrutura

- `coletor/`: programa em Python que lê as fontes e grava `site/dados/concursos.json` e as
  provas de cada concurso em `site/dados/provas/`.
  Cada fonte é um arquivo em `coletor/fontes/`.
- `site/`: a página (HTML, CSS e JavaScript, sem dependências).
- `testes/`: testes do coletor e das regras de filtro.
- `.github/workflows/atualizar.yml`: coleta e publicação automáticas.

## Rodar no computador

```bash
pip install -r requirements.txt
```

```bash
python -m coletor
```

```bash
python -m http.server --directory site
```

Testes:

```bash
python -m unittest discover -s testes -t . && node --test testes/*.test.mjs
```
