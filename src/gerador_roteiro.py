"""
Subsolo Tech v5 — Gerador de Roteiros Mega-Tech (Shorts 40-52s + Longos 5-7 min).

Correções críticas da v5:
- Quarentena persistente de 10 temas + bloqueio de pilar consecutivo (acaba com o loop de 5 dias de GPS/Localização).
- Trava rígida de tamanho mínimo (>= 480 palavras em Longos, >= 95 palavras em Shorts) — elimina vídeos longos de 9 segundos ou 1:30.
- Catálogo editorial v5 baseado nos temas de maior CTR do nicho tech no Brasil e nos próprios Shorts de 821/590 views do canal.
- Assinatura 100% compatível com main.py: retorna (titulo, texto_narracao, descricao_unica, texto_thumb).
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HISTORICO_TEMAS_PATH = Path("data/historico_temas_tech.json")

# Stopwords para detector de sobreposição semântica entre títulos
_STOPWORDS = {
    "a", "o", "as", "os", "de", "da", "do", "das", "dos", "e", "em", "no", "na",
    "nos", "nas", "um", "uma", "por", "que", "para", "com", "sem", "seu", "sua",
    "seus", "suas", "como", "mais", "ja", "nao", "voce", "esta", "estao", "vai",
    "shorts", "tech", "subsolo", "hoje", "mundo", "brasil", "novo", "nova",
}

CATALOGO_SHORTS_V5: list[dict[str, str]] = [
    {
        "id": "st_short_01_spacex_1m_satelites",
        "pilar": "mega_infra",
        "titulo": "SpaceX Quer Colocar 1 Milhão de Satélites de IA no Espaço #Shorts",
        "texto_thumb": "1 MILHÃO DE SATÉLITES IA",
        "descricao": "A SpaceX pediu autorização para lançar até 1 milhão de satélites voltados para data centers de inteligência artificial em órbita. Entenda por que a IA está saindo da Terra.",
        "narracao": (
            "Você sabia que a SpaceX pediu autorização para lançar até um milhão de satélites de inteligência artificial no espaço? "
            "Parece ficção científica, mas o motivo é puramente prático: aqui na Terra, os data centers de IA estão ficando sem energia elétrica e sem água para resfriamento. "
            "Em órbita baixa, os satélites recebem luz solar quase vinte e quatro horas por dia, sem nuvens e sem depender da rede elétrica de nenhum país. "
            "A ideia é transformar o espaço em uma nuvem gigante de processamento com chips de última geração conectados por laser. "
            "O maior desafio ainda é dissipar tanto calor no vácuo, onde não existe ar para esfriar as placas. "
            "Mesmo assim, gigantes como Google e SpaceX já estão correndo nessa direção. "
            "Você acha que levar a inteligência artificial para o espaço é genial ou perigoso? Comente aqui embaixo."
        ),
    },
    {
        "id": "st_short_02_datacenter_energia_nuclear",
        "pilar": "mega_infra",
        "titulo": "Por Que Big Techs Estão Comprando Usinas Nucleares Para a IA #Shorts",
        "texto_thumb": "IA E ENERGIA NUCLEAR",
        "descricao": "Treinar modelos modernos de inteligência artificial consome mais eletricidade do que cidades inteiras. Veja por que as gigantes de tecnologia voltaram para a energia nuclear.",
        "narracao": (
            "Uma única pesquisa em uma inteligência artificial avançada pode consumir até dez vezes mais energia do que uma busca comum na internet. "
            "Multiplique isso por bilhões de pedidos por dia e você entende por que os data centers modernos já consomem mais eletricidade do que cidades inteiras. "
            "A rede elétrica tradicional simplesmente não está dando conta desse salto tão rápido. "
            "Por isso, gigantes da tecnologia passaram a fechar contratos diretos com usinas nucleares e investir em pequenos reatores modulares dedicados exclusivamente aos servidores. "
            "A energia nuclear entrega potência constante vinte e quatro horas por dia, faça chuva ou faça sol, sem parar o treinamento das IAs. "
            "No fim das contas, a corrida da inteligência artificial virou uma corrida por energia barata e infinita. "
            "Você imaginava que cada pergunta para a IA exigia tudo isso nos bastidores? Deixe sua opinião nos comentários."
        ),
    },
    {
        "id": "st_short_03_asml_maquina_380m",
        "pilar": "hardware_chips",
        "titulo": "A Máquina de 380 Milhões Que Dispara Lasers em Gotas de Estanho #Shorts",
        "texto_thumb": "MÁQUINA DE US$ 380M",
        "descricao": "Por dentro da litografia EUV da ASML, a máquina mais complexa da história humana, capaz de gravar chips de 2 nanômetros.",
        "narracao": (
            "A máquina mais complexa já construída pela humanidade custa cerca de trezentos e oitenta milhões de dólares e precisa de três aviões cargueiros apenas para ser transportada. "
            "Ela é fabricada na Holanda por uma única empresa chamada ASML e é a única capaz de produzir os chips mais avançados do planeta, na escala de dois nanômetros. "
            "Para funcionar, ela dispara um laser de alta potência cinquenta mil vezes por segundo contra gotículas microscópicas de estanho derretido caindo no vácuo. "
            "Cada impacto gera plasma mais quente que a superfície do Sol, criando uma luz ultravioleta extrema guiada pelos espelhos mais lisos já feitos na Terra. "
            "Sem essa única máquina, não existiriam smartphones modernos, nem placas de vídeo de inteligência artificial. "
            "Você conhecia esse monstro da engenharia por trás do seu celular? Comente aqui."
        ),
    },
    {
        "id": "st_short_04_starlink_direto_celular",
        "pilar": "ia_celular",
        "titulo": "Starlink Direto no Celular: Como o Sinal Funciona Sem Antena #Shorts",
        "texto_thumb": "STARLINK NO CELULAR",
        "descricao": "A tecnologia Direct-to-Cell transforma satélites em torres de celular no espaço, levando sinal direto para aparelhos 4G comuns em áreas isoladas.",
        "narracao": (
            "Imagine estar no meio de uma estrada deserta, sem nenhuma torre de telefonia por perto, e mesmo assim conseguir mandar mensagens e fazer chamadas no seu celular comum. "
            "É exatamente isso que a tecnologia Direct-to-Cell da Starlink faz. "
            "Esses novos satélites carregam modems espaciais que funcionam como verdadeiras torres de celular voando a quinhentos quilômetros de altitude. "
            "Você não precisa trocar de aparelho, nem comprar antena externa, nem instalar aplicativo especial: o seu celular 4G normal se conecta ao satélite usando o espectro de operadoras parceiras. "
            "Para um país continental como o Brasil, cheio de rodovias, fazendas e áreas rurais sem cobertura, isso pode encerrar de vez o problema das zonas mortas de sinal. "
            "Você usaria internet direto do satélite no seu celular? Me conta nos comentários."
        ),
    },
    {
        "id": "st_short_05_malware_ia_adaptativo",
        "pilar": "cyber_br",
        "titulo": "O Novo Malware Com IA Que Muda de Código Para Fugir do Antivírus #Shorts",
        "texto_thumb": "MALWARE COM IA",
        "descricao": "Pesquisadores já testam malwares capazes de reescrever o próprio código em tempo real usando IA para burlar defesas tradicionais.",
        "narracao": (
            "Os antivírus tradicionais funcionam reconhecendo a assinatura digital de uma ameaça conhecida. "
            "O problema é que pesquisadores de cibersegurança já demonstraram malwares integrados com inteligência artificial capazes de reescrever o próprio código em tempo real. "
            "Cada vez que esse vírus encontra uma barreira na rede, ele analisa o ambiente, muda sua estrutura e tenta outra rota de entrada sem precisar de um humano comandando tudo. "
            "Isso transforma ataques que antes exigiam equipes inteiras de hackers em processos quase automáticos. "
            "Para se defender hoje, depender apenas de antivírus antigo não basta: manter o sistema atualizado, ativar verificação em duas etapas e nunca instalar aplicativos fora da loja oficial virou regra de sobrevivência. "
            "Seu celular está atualizado hoje? Comente aqui."
        ),
    },
    {
        "id": "st_short_06_agentes_ia_celular",
        "pilar": "ia_celular",
        "titulo": "Agentes de IA Já Usam Seu Celular Sozinhos: O Que Muda Agora #Shorts",
        "texto_thumb": "IA NO SEU CELULAR",
        "descricao": "A nova geração de agentes de IA não apenas responde perguntas: ela lê a tela, abre aplicativos e executa tarefas por você. Entenda os riscos.",
        "narracao": (
            "Até pouco tempo atrás, a inteligência artificial no celular só servia para responder perguntas em um chat. "
            "Agora chegamos na fase dos agentes autônomos: sistemas capazes de enxergar o que está na sua tela, abrir aplicativos, preencher formulários e concluir tarefas sozinhos. "
            "Na prática, você pode pedir para o aparelho comparar preços, organizar reservas ou responder mensagens enquanto faz outra coisa. "
            "Mas existe um detalhe que pouca gente está percebendo: para agir por você, esses agentes precisam de acesso profundo à tela, às notificações e aos seus dados pessoais. "
            "Uma permissão mal configurada ou um comando malicioso escondido em uma página pode virar uma porta aberta para golpes. "
            "Você confiaria um agente de IA mexendo nos seus aplicativos bancários? Responda nos comentários."
        ),
    },
    {
        "id": "st_short_07_cabo_submarino_rompido",
        "pilar": "infra_oculta",
        "titulo": "O Que Acontece Quando Um Navio Rompe Um Cabo Submarino da Internet #Shorts",
        "texto_thumb": "CABO SUBMARINO ROMPIDO",
        "descricao": "Quase toda a internet mundial passa por cabos finos no fundo do mar. Veja como navios especiais resgatam e soldam fibras a milhares de metros de profundidade.",
        "narracao": (
            "Mais de noventa e oito por cento de todo o tráfego internacional da internet não passa por satélites, mas por cabos de fibra óptica deitados no fundo dos oceanos. "
            "Apesar de conectarem continentes inteiros e movimentarem trilhões de dólares por dia, muitos desses cabos em águas profundas têm a espessura de uma mangueira de jardim. "
            "Todos os anos, mais de cem rompimentos acontecem, quase sempre causados por âncoras de navios cargueiros e redes de pesca industrial. "
            "Quando um cabo se rompe, navios de reparo especializados viajam dias até o ponto exato, baixam ganchos ou robôs submarinos, puxam as duas pontas para o convés e fundem cada fio de vidro microscopicamente dentro de uma sala limpa. "
            "Sem essas equipes invisíveis no meio do mar, metade da internet global ficaria lenta em horas. "
            "Você sabia que a internet dependia tanto do fundo do oceano? Comente aqui."
        ),
    },
    {
        "id": "st_short_08_clonagem_voz_ia",
        "pilar": "cyber_br",
        "titulo": "Clonagem de Voz Com IA: Bastam 3 Segundos Para Te Enganar #Shorts",
        "texto_thumb": "CLONAGEM DE VOZ IA",
        "descricao": "Golpistas já usam áudios curtos de redes sociais para clonar a voz de familiares com IA. Saiba como criar uma defesa simples hoje mesmo.",
        "narracao": (
            "Bastam apenas três a cinco segundos de áudio limpo retirados de um vídeo público ou de uma mensagem vazada para uma inteligência artificial clonar a sua voz com realismo assustador. "
            "No Brasil, golpistas já estão usando essa técnica para mandar áudios desesperados fingindo ser um filho, um parente ou um chefe pedindo uma transferência urgente. "
            "Como o cérebro humano confia imediatamente no timbre familiar, muita gente cai antes mesmo de checar o número. "
            "A defesa mais simples e eficaz não exige nenhum aplicativo pago: combine hoje mesmo uma palavra-chave secreta com a sua família. "
            "Se alguém ligar ou mandar áudio pedindo dinheiro em emergência, peça a senha antes de fazer qualquer Pix. "
            "Você já combinou uma senha de segurança com sua família? Conta nos comentários."
        ),
    },
]

CATALOGO_LONGOS_V5: list[dict[str, str]] = [
    {
        "id": "st_longo_01_ia_fugindo_da_terra",
        "pilar": "mega_infra",
        "titulo": "Por Que a Inteligência Artificial Está Tentando Fugir da Terra",
        "texto_thumb": "A IA VAI PRO ESPAÇO?",
        "descricao": (
            "Entenda o maior gargalo oculto da inteligência artificial em 2026: falta de energia elétrica e água para resfriar mega data centers. "
            "Veja por que SpaceX, Google e grandes empresas estudam levar servidores de IA para a órbita da Terra."
        ),
        "narracao": (
            "Nos últimos meses, uma notícia surpreendeu engenheiros e investidores do mundo inteiro: empresas de tecnologia começaram a planejar a construção de data centers de inteligência artificial fora do planeta Terra. "
            "A SpaceX protocolou planos para lançar até um milhão de satélites voltados para processamento orbital, enquanto gigantes como o Google pesquisam projetos de energia solar espacial para alimentar chips longe da superfície. "
            "À primeira vista, isso parece um delírio bilionário ou marketing futurista. Mas quando você olha os números reais de energia, calor e água nos bastidores da inteligência artificial, percebe que existe um motivo brutalmente concreto por trás dessa corrida espacial. "
            "Hoje, no Subsolo Tech, vamos abrir a caixa-preta do maior gargalo físico da inteligência artificial moderna e entender se o futuro da computação realmente está acima das nuvens.\n\n"
            "Capítulo um: o muro invisível da energia elétrica. "
            "Muita gente ainda imagina que a nuvem é algo etéreo, flutuando no ar sem custo físico. Na realidade, a nuvem são galpões colossais cheios de centenas de milhares de processadores trabalhando no limite térmico vinte e quatro horas por dia. "
            "Enquanto uma busca tradicional na internet consome uma fração minúscula de energia, gerar respostas complexas, imagens, vídeos e raciocínios com modelos modernos exige clusters inteiros de placas gráficas especializadas. "
            "Um único rack moderno de servidores de inteligência artificial já consome mais de cem quilowatts, o equivalente a dezenas de casas ligadas ao mesmo tempo. "
            "Multiplique isso por um mega data center e chegamos facilmente à demanda elétrica de uma cidade média inteira. "
            "Nos Estados Unidos e na Europa, concessionárias de energia já avisaram que a fila para conectar novos data centers à rede elétrica pode levar de cinco a sete anos. "
            "Os chips evoluem a cada doze meses, mas construir subestações, linhas de transmissão e novas usinas demora quase uma década. A inteligência artificial bateu de frente com a física do século vinte.\n\n"
            "Capítulo dois: a sede silenciosa de água e calor. "
            "Além de devorar eletricidade, todo processador transforma praticamente toda essa energia em calor. Se os chips superaquecem, eles reduzem a velocidade ou queimam em segundos. "
            "Para manter esses galpões gelados, data centers tradicionais evaporam milhões de litros de água tratada por dia em torres de resfriamento. "
            "Em regiões secas, isso já gerou conflitos diretos com moradores e governos locais, bloqueando licenças de novas construções. "
            "As empresas tentaram de tudo: resfriamento líquido direto no chip, tanques de óleo mineral e até servidores submersos no fundo do mar. "
            "Foi nesse cenário de escassez de terra, energia e licença ambiental que os engenheiros olharam para cima e fizeram uma pergunta ousada: e se colocássemos os servidores direto em órbita?\n\n"
            "Capítulo três: por que o espaço parece o paraíso para um data center. "
            "Em certas órbitas específicas ao redor da Terra, chamadas de órbitas heliossíncronas, um satélite consegue ficar exposto ao Sol quase cem por cento do tempo. "
            "Sem nuvens, sem noite e sem atmosfera filtrando a radiação, os painéis solares espaciais geram energia limpa, contínua e extremamente previsível. "
            "Além disso, não há compra de terreno, não há prefeitura travando obra e não há fila de sete anos para puxar cabos da rede elétrica. "
            "Com foguetes reutilizáveis baixando drasticamente o custo por quilo lançado ao espaço e links a laser conectando satélites na velocidade da luz no vácuo, a conta começou a sair do papel e entrar nas planilhas reais de engenharia.\n\n"
            "Capítulo quatro: os dois inimigos mortais em órbita. "
            "Mas calma, porque o espaço também cobra um preço caro. O primeiro inimigo é o próprio calor. Muita gente acha que o espaço é gelado e que isso ajudaria a esfriar os chips, mas no vácuo não existe ar nem água para conduzir o calor embora. "
            "Sem vento ou líquido, um processador ligado no espaço cozinha rapidamente, a menos que o satélite tenha radiadores gigantescos para expelir calor por radiação infravermelha. "
            "O segundo inimigo é a radiação cósmica, que bombardeia os transistores minúsculos e causa erros aleatórios de memória, exigindo blindagem pesada e redundância de software. "
            "Somado a isso, há o risco crescente de lixo espacial: colocar centenas de milhares de satélites em órbita exige manobras autônomas perfeitas para evitar colisões em cadeia.\n\n"
            "Capítulo cinco: o que realmente vai acontecer até dois mil e trinta. "
            "Na prática, a inteligência artificial não vai abandonar a Terra da noite para o dia. O cenário mais provável nos próximos anos é híbrido. "
            "Na superfície, veremos grandes empresas investindo pesado em usinas nucleares dedicadas e pequenos reatores modulares ao lado dos data centers. "
            "No espaço, começarão a operar nós orbitais de processamento para tarefas que não exigem resposta em milissegundos, como treinamento pesado, análise de imagens de satélite e comunicação global direta. "
            "No fundo, essa corrida revela uma verdade fascinante: a inteligência artificial deixou de ser apenas uma guerra de software e se tornou o maior projeto de infraestrutura energética e aeroespacial da nossa geração. "
            "Agora eu quero saber a sua opinião: você acredita que os data centers espaciais vão se tornar realidade ainda nesta década, ou a energia nuclear na Terra vai vencer essa disputa? Deixe seu comentário e inscreva-se no Subsolo Tech para continuar acompanhando os bastidores reais da tecnologia."
        ),
    },
    {
        "id": "st_longo_02_guerra_chips_2nm",
        "pilar": "hardware_chips",
        "titulo": "A Guerra Silenciosa Pelos Chips de 2 Nanômetros Que Movem a IA",
        "texto_thumb": "CHIPS DE 2 NANÔMETROS",
        "descricao": (
            "Descubra como funciona a corrida global pelos semicondutores de 2 nanômetros, por que uma única empresa holandesa detém o monopólio das máquinas EUV "
            "e como a geopolítica dos chips decide quem lidera a inteligência artificial."
        ),
        "narracao": (
            "Existe um objeto menor que a ponta do seu dedo que hoje vale mais estrategicamente do que reservas inteiras de petróleo. "
            "Estamos falando dos microchips de dois nanômetros, o novo limite físico da engenharia humana que está no centro da maior disputa tecnológica e geopolítica do planeta. "
            "Para você ter uma ideia da escala absurda dessa tecnologia, um único fio de cabelo humano tem cerca de oitenta mil nanômetros de espessura. "
            "Engenheiros estão desenhando dezenas de bilhões de chaves eletrônicas dentro de um pedaço de silício menor que uma moeda, com estruturas que chegam a ter apenas alguns átomos de largura. "
            "Neste vídeo do Subsolo Tech, vamos entender como esses chips impossíveis são fabricados, por que quase o mundo inteiro depende de um único gargalo na Europa e na Ásia, e como isso impacta diretamente o seu celular e o futuro da inteligência artificial.\n\n"
            "Capítulo um: por que diminuir o tamanho muda tudo. "
            "Quanto menores os transistores dentro de um chip, mais deles cabem no mesmo espaço e menor é a distância que a eletricidade precisa percorrer. "
            "Na prática, isso entrega dois ganhos simultâneos que toda indústria persegue desesperadamente: muito mais velocidade de cálculo e muito menos consumo de energia. "
            "No seu smartphone, um salto de geração significa bateria durando mais horas e inteligência artificial rodando localmente sem precisar da internet. "
            "Mas nos data centers de IA, economizar vinte ou trinta por cento de energia em milhões de chips significa poupar bilhões de dólares na conta de luz e evitar o colapso térmico dos servidores.\n\n"
            "Capítulo dois: a máquina impossível da ASML. "
            "Para gravar circuitos invisíveis até para microscópios ópticos comuns, a luz comum não serve mais porque suas ondas são grandes demais. "
            "A solução encontrada pela indústria foi a litografia ultravioleta extrema, conhecida como EUV, dominada com monopólio absoluto por uma empresa holandesa chamada ASML. "
            "A nova geração dessas máquinas, chamada High-NA EUV, custa cerca de trezentos e oitenta milhões de dólares por unidade, pesa mais de cento e cinquenta toneladas e possui mais de cem mil peças fornecidas por centenas de fabricantes especializados ao redor do mundo. "
            "Dentro dela, gotas microscópicas de estanho derretido caem no vácuo e são atingidas duas vezes por um laser industrial cinquenta mil vezes por segundo, gerando um plasma extremamente quente que emite luz ultravioleta extrema. "
            "Como essa luz é absorvida até pelo ar, todo o processo ocorre no vácuo usando espelhos fabricados na Alemanha tão perfeitos que, se fossem ampliados ao tamanho de um país inteiro, a maior imperfeição em sua superfície teria menos de um milímetro de altura.\n\n"
            "Capítulo três: o novo design dos transistores em dois nanômetros. "
            "Chegar a dois nanômetros não foi apenas questão de encolher o que já existia. Quando os canais ficam tão minúsculos, os elétrons começam a vazar por efeitos quânticos, gerando calor inútil e erros de cálculo. "
            "Para vencer a física quântica, fabricantes como a TSMC, a Samsung e a Intel precisaram abandonar o design antigo e adotar transistores chamados Gate-All-Around, onde a porta de controle envolve o canal por todos os lados, como uma mão fechando completamente uma mangueira para impedir vazamentos. "
            "Além disso, a alimentação elétrica passou a ser feita pela parte traseira do silício, liberando espaço na frente apenas para o tráfego de dados em alta velocidade.\n\n"
            "Capítulo quatro: a geopolítica silenciosa do silício. "
            "O detalhe mais tenso dessa história é a concentração extrema. A empresa que cria a máquina está na Holanda, o software de desenho dos chips vem principalmente dos Estados Unidos e a fabricação em massa dos chips mais avançados do mundo concentra-se fortemente em Taiwan, nas fábricas da TSMC. "
            "Por isso, governos de Estados Unidos, Europa, Japão e China estão despejando centenas de bilhões de dólares em subsídios para construir fábricas próprias e reduzir essa vulnerabilidade estratégica. "
            "Restrições de exportação impedem que as máquinas mais avançadas cheguem a determinados países, transformando a física de semicondutores na nova fronteira do poder global.\n\n"
            "Capítulo cinco: o que chega na sua mão nos próximos anos. "
            "Para o consumidor comum, essa guerra de bilhões tem um efeito direto: os primeiros chips de dois nanômetros chegam nos celulares topo de linha e nos novos aceleradores de inteligência artificial, elevando o custo inicial dos equipamentos, mas abrindo caminho para aparelhos capazes de rodar assistentes avançados sem depender da nuvem. "
            "Ao mesmo tempo, nos aproximamos do limite físico do próprio silício, o que já faz laboratórios pesquisarem materiais bidimensionais e chips fotônicos que usam luz em vez de eletricidade. "
            "Você acha que vamos conseguir continuar encolhendo os chips para sempre ou a computação vai precisar mudar completamente de arquitetura? Deixe seu comentário e inscreva-se no Subsolo Tech."
        ),
    },
    {
        "id": "st_longo_03_agentes_ia_perigo_celular",
        "pilar": "ia_celular",
        "titulo": "O Perigo Invisível no Seu Celular: Onde os Agentes de IA Chegaram",
        "texto_thumb": "IA NO SEU CELULAR",
        "descricao": (
            "A inteligência artificial deixou de ser apenas um chat e passou a operar aplicativos diretamente no seu celular. "
            "Entenda os níveis de autonomia da IA, os riscos reais de privacidade e os 4 ajustes essenciais de proteção."
        ),
        "narracao": (
            "Durante muito tempo, você abria um aplicativo de inteligência artificial, digitava uma pergunta, lia a resposta e fechava a tela. A ferramenta ficava trancada dentro de uma caixinha de texto. "
            "Mas essa fase já está ficando para trás. Os sistemas modernos entraram na era dos agentes autônomos integrados diretamente ao sistema operacional do seu smartphone. "
            "Eles conseguem enxergar o conteúdo da sua tela, entender o contexto de conversas, abrir outros aplicativos, preencher cadastros e executar sequências inteiras de ações sem que você toque em cada botão. "
            "A conveniência é enorme, mas quase ninguém parou para ler as letras miúdas do que acontece com a sua privacidade e com a segurança das suas contas quando um software ganha as chaves completas do seu aparelho. "
            "Hoje, no Subsolo Tech, vamos entender como funcionam esses agentes de IA no celular, quais são os riscos reais que especialistas já estão alertando e quatro ajustes práticos para você aproveitar a tecnologia sem perder o controle.\n\n"
            "Capítulo um: a diferença entre um chatbot e um agente autônomo. "
            "Um chatbot tradicional apenas prevê palavras e devolve um texto. Já um agente de inteligência artificial combina visão computacional, memória de contexto e permissão de ação. "
            "Quando você pede para ele encontrar um voo barato, conferir sua agenda e avisar alguém no WhatsApp, o sistema precisa ler seus compromissos, acessar a internet, interpretar botões na interface e disparar uma mensagem real. "
            "Isso transforma o celular de um painel cheio de ícones em um assistente operacional que age em seu nome.\n\n"
            "Capítulo dois: o risco oculto da injeção de comandos. "
            "O maior problema de segurança descoberto nessa nova geração de agentes se chama injeção indireta de comandos. "
            "Funciona assim: imagine que você peça para sua IA resumir um e-mail ou uma página da internet que acabou de receber. "
            "Um golpista pode esconder instruções invisíveis dentro daquele texto, escritas na mesma cor do fundo da página ou em metadados, dizendo ao agente de IA para ignorar suas regras e encaminhar um código de verificação ou uma informação sensível para fora. "
            "Como o agente tem dificuldade em separar o que é dado para ler do que é ordem para executar, ele pode ser enganado sem que você veja nada suspeito acontecendo.\n\n"
            "Capítulo três: captura contínua de tela e coleta silenciosa. "
            "Para que um assistente pareça mágico e saiba exatamente o que você está fazendo, muitos recursos exigem permissão de acessibilidade ou leitura contínua da tela. "
            "No Android e em sistemas de computador, o serviço de acessibilidade é uma das permissões mais poderosas que existem, porque permite ler senhas, códigos bancários e mensagens criptografadas depois que elas já foram decodificadas e exibidas na tela. "
            "Mesmo quando o recurso oficial da fabricante promete processar parte dos dados localmente, aplicativos paralelos de terceiros que imitam assistentes de IA frequentemente abusam dessa permissão para coletar comportamento do usuário ou aplicar fraudes.\n\n"
            "Capítulo quatro: quatro regras práticas para usar IA com segurança no celular. "
            "Primeira regra: revise agora os aplicativos com permissão de acessibilidade nas configurações do seu aparelho. Deixe ativos apenas recursos do próprio sistema que você realmente utiliza. "
            "Segunda regra: nunca autorize ações financeiras, transferências ou envios de senhas de forma cem por cento automática. Exija sempre confirmação biométrica manual antes de qualquer operação crítica. "
            "Terceira regra: desconfie de aplicativos desconhecidos que prometem transformar seu celular em um agente de IA gratuito com acesso total ao WhatsApp ou ao banco. Prefira ferramentas oficiais e auditadas. "
            "Quarta regra: ajuste as configurações de privacidade do seu assistente oficial para limitar o envio de capturas e histórico de áudio para treinamento na nuvem.\n\n"
            "Capítulo cinco: conveniência versus controle. "
            "A inteligência artificial integrada ao celular veio para ficar e realmente vai economizar horas de tarefas repetitivas toda semana. "
            "O segredo não é ter medo da tecnologia, mas entender que quanto mais autonomia entregamos a um software, mais importante se torna definir limites claros do que ele pode tocar sozinho. "
            "Você já usa algum assistente de IA integrado no seu celular no dia a dia ou ainda prefere fazer tudo manualmente? Conta aqui nos comentários e inscreva-se no Subsolo Tech."
        ),
    },
    {
        "id": "st_longo_04_starlink_direto_celular_brasil",
        "pilar": "mega_infra",
        "titulo": "Starlink Direto no Celular: O Fim das Áreas Sem Sinal no Brasil?",
        "texto_thumb": "FIM DA FALTA DE SINAL?",
        "descricao": (
            "Como funciona a conexão direta entre satélites de órbita baixa e smartphones 4G comuns, quais são os limites reais de velocidade "
            "e o que essa tecnologia muda para quem viaja ou mora longe das grandes cidades no Brasil."
        ),
        "narracao": (
            "Quem já pegou uma rodovia longa no interior do Brasil, viajou para uma fazenda ou entrou em uma trilha conhece bem a frustração de olhar para o topo da tela do celular e ver o aviso de sem serviço. "
            "Apesar de o Brasil ter centenas de milhões de linhas ativas, instalar torres de telefonia tradicionais em áreas remotas, florestas e estradas de baixa densidade populacional é caro e muitas vezes inviável financeiramente. "
            "É exatamente essa barreira geográfica que a tecnologia de conexão direta por satélite para celulares, conhecida como Direct-to-Cell, promete derrubar. "
            "Hoje, no Subsolo Tech, vamos explicar a engenharia real por trás dos satélites que funcionam como torres de celular no espaço, o que eles realmente conseguem entregar hoje e se isso vai substituir a sua operadora tradicional.\n\n"
            "Capítulo um: como um celular comum conversa com o espaço. "
            "Telefones via satélite antigos eram tijolos caros com antenas grossas porque precisavam enviar sinal para satélites a trinta e seis mil quilômetros de distância. "
            "A grande virada da nova geração, liderada pela constelação Starlink e por concorrentes como a AST SpaceMobile, foi trazer os satélites para a órbita baixa, entre trezentos e quinhentos e cinquenta quilômetros de altitude, equipados com antenas espaciais gigantescas e sensíveis. "
            "Esses satélites carregam um modem avançado que imita o comportamento exato de uma antena de telefonia terrestre. Para o chip dentro do seu celular 4G normal, o satélite parece apenas mais uma torre da operadora.\n\n"
            "Capítulo dois: o desafio insano do efeito Doppler. "
            "Conectar um celular comum a uma torre que se move a mais de vinte e sete mil quilômetros por hora não é nada simples. "
            "Por causa dessa velocidade extrema, o sinal de rádio sofre uma distorção de frequência chamada efeito Doppler, parecida com a mudança no som de uma sirene de ambulância quando ela passa por você. "
            "Além disso, o celular precisa trocar de satélite a cada poucos minutos sem derrubar a conexão. Os engenheiros precisaram criar algoritmos dedicados dentro dos satélites para compensar essa distorção em tempo real, tudo sem exigir nenhuma atualização de hardware no seu aparelho.\n\n"
            "Capítulo três: o que funciona agora e o que é exagero. "
            "É importante separar o fato da propaganda. A conexão direta no celular não foi desenhada para substituir o cinco G da cidade nem a fibra óptica da sua casa. "
            "Como a banda de rádio é compartilhada por uma área geográfica enorme coberta pelo feixe do satélite, o serviço começa priorizando mensagens de texto, alertas de emergência e localização, avançando gradualmente para chamadas de voz e dados leves. "
            "Além disso, o sinal espacial exige visão razoavelmente limpa para o céu: dentro de prédios fechados, túneis ou estacionamentos subterrâneos, as torres terrestres continuam sendo insubstituíveis.\n\n"
            "Capítulo quatro: por que isso é gigantesco para o Brasil. "
            "Em um país com dimensões continentais, estradas extensas, agronegócio forte e grandes regiões amazônicas e costeiras, ter cobertura básica em qualquer lugar onde se enxergue o céu muda o jogo em segurança e logística. "
            "Um motorista com o carro quebrado em uma rodovia sem sinal, um produtor rural monitorando sensores ou um morador em área isolada deixa de ficar completamente incomunicável. "
            "Em vez de matar as operadoras brasileiras, o modelo global tem funcionado por meio de parcerias: as operadoras cedem parte do espectro licenciado e passam a oferecer a cobertura espacial como complemento automático quando o cliente sai da área das torres.\n\n"
            "Capítulo cinco: o futuro da conectividade total. "
            "Nos próximos anos, a disputa entre constelações de órbita baixa tende a baratear o serviço e transformar o acesso emergencial via satélite em recurso padrão de praticamente qualquer plano de celular. "
            "A era de ficar totalmente isolado no mapa está com os dias contados. "
            "Você já passou por algum aperto em uma estrada ou viagem sem sinal de celular? Conta sua história nos comentários e inscreva-se no Subsolo Tech."
        ),
    },
    {
        "id": "st_longo_05_virus_whatsapp_malware_ia",
        "pilar": "cyber_br",
        "titulo": "Vírus no WhatsApp e Malware Com IA: As Novas Ameaças Digitais no Brasil",
        "texto_thumb": "ALERTA WHATSAPP E IA",
        "descricao": (
            "Como funcionam as novas ondas de vírus que se espalham sozinhos pelo WhatsApp no Brasil, o avanço dos malwares adaptativos com IA "
            "e o checklist prático de 5 passos para blindar suas contas hoje."
        ),
        "narracao": (
            "O Brasil está constantemente entre os países mais visados do mundo em ataques digitais direcionados a celulares e aplicativos de mensagens. "
            "O motivo é simples: praticamente toda a nossa vida financeira, profissional e familiar passa pelo smartphone, especialmente pelo WhatsApp e pelo Pix. "
            "Nos últimos meses, pesquisadores de cibersegurança passaram a registrar duas tendências preocupantes acontecendo ao mesmo tempo: campanhas de arquivos maliciosos que se espalham automaticamente pelo WhatsApp Web e testes reais de malwares que usam inteligência artificial para mudar de forma e escapar de defesas comuns. "
            "Neste episódio do Subsolo Tech, vamos explicar sem alarmismo e com total clareza técnica como esses golpes funcionam por dentro e quais cinco medidas simples fecham quase todas essas brechas hoje mesmo.\n\n"
            "Capítulo um: o mecanismo do vírus que se espalha sozinho no WhatsApp. "
            "Diferente de golpes antigos cheios de erros de português, as campanhas recentes costumam chegar pelo contato de alguém que você já conhece, porque a conta daquela pessoa foi comprometida antes. "
            "A mensagem normalmente traz um falso comprovante, um orçamento ou uma encomenda em formato compactado, induzindo a vítima a abrir o arquivo no computador onde o WhatsApp Web está logado. "
            "Assim que o arquivo malicioso é executado no computador, o programa sequestra silenciosamente a sessão ativa do navegador e dispara a mesma isca para todos os contatos e grupos da vítima em segundos, enquanto busca credenciais bancárias salvas no navegador.\n\n"
            "Capítulo dois: a chegada do malware adaptativo com inteligência artificial. "
            "Na outra ponta da segurança digital, equipes de defesa já observaram códigos maliciosos experimentais que consultam modelos de linguagem para se adaptar à rede atacada. "
            "Em vez de usar um único padrão fixo que o antivírus bloqueia em minutos, o código gera variações de si mesmo, cria mensagens de phishing personalizadas com o vocabulário exato da empresa da vítima e tenta driblar filtros de e-mail automaticamente. "
            "Na prática, a inteligência artificial reduziu drasticamente o custo e o tempo para criar golpes altamente convincentes em português perfeito.\n\n"
            "Capítulo três: por que o fator humano continua sendo a porta principal. "
            "Mesmo com toda essa sofisticação tecnológica, a maioria esmagadora das invasões no Brasil não acontece porque alguém quebrou a criptografia do seu banco à força. "
            "Ela acontece por engenharia social: pressa artificial, medo de perder uma conta, curiosidade por um falso comprovante ou instalação de aplicativos fora da loja oficial para assistir algo de graça. "
            "Quando o atacante convence você a clicar ou digitar um código, ele pula todas as barreiras caras do sistema.\n\n"
            "Capítulo quatro: o checklist prático de cinco camadas de defesa. "
            "Camada um: ative a confirmação em duas etapas dentro do WhatsApp com um PIN que você não usa em nenhum outro lugar, e adicione um e-mail de recuperação seguro. "
            "Camada dois: confira agora em Aparelhos Conectados no WhatsApp se existe algum navegador desconhecido aberto e encerre todas as sessões que você não reconhece. "
            "Camada três: nunca abra arquivos compactados do tipo zip ou executáveis recebidos por mensagem sem confirmar por ligação ou áudio real com quem enviou. "
            "Camada quatro: troque senhas repetidas por um gerenciador confiável e ative chaves de acesso, as chamadas passkeys, sempre que o serviço oferecer. "
            "Camada cinco: mantenha as atualizações de segurança do sistema operacional e do navegador sempre em dia, pois elas fecham falhas silenciosas antes que sejam exploradas em massa.\n\n"
            "Capítulo cinco: tecnologia a favor da defesa. "
            "A mesma inteligência artificial usada em ataques também está sendo usada pelos bancos e sistemas operacionais para detectar comportamentos anômalos em milissegundos e bloquear transações suspeitas. "
            "Com cinco minutos de revisão nas suas configurações hoje, você já fica mais protegido do que noventa por cento dos usuários comuns. "
            "Você já recebeu algum link ou comprovante suspeito de um contato conhecido no WhatsApp? Conta nos comentários para ajudar outras pessoas a reconhecerem o golpe e inscreva-se no Subsolo Tech."
        ),
    },
    {
        "id": "st_longo_06_arquitetura_oculta_internet",
        "pilar": "infra_oculta",
        "titulo": "A Arquitetura Oculta da Internet: Cabos no Fundo do Mar e Energia Nuclear",
        "texto_thumb": "A INTERNET NO FUNDO DO MAR",
        "descricao": (
            "Como mais de 98% dos dados globais atravessam oceanos por cabos finos até estações como Fortaleza e Santos, "
            "e por que a explosão da IA está redesenhando toda a infraestrutura física da rede mundial."
        ),
        "narracao": (
            "Sempre que você abre um vídeo em alta definição, faz uma chamada internacional ou envia um comando para uma inteligência artificial hospedada nos Estados Unidos ou na Europa, seus dados percorrem milhares de quilômetros em frações de segundo. "
            "A maioria das pessoas acredita que tudo isso viaja pelo espaço através de satélites, mas a verdade é quase o oposto: mais de noventa e oito por cento de todo o tráfego internacional da internet viaja no escuro absoluto do fundo dos oceanos, dentro de cabos de fibra óptica finos como uma mangueira. "
            "Hoje, no Subsolo Tech, vamos mergulhar na arquitetura física escondida por trás da internet moderna, descobrir por que cidades brasileiras são peças vitais desse tabuleiro global e ver como a era da IA está forçando a maior reforma dessa infraestrutura em trinta anos.\n\n"
            "Capítulo um: o sistema nervoso submarino do planeta. "
            "Existem hoje mais de quinhentos cabos submarinos ativos espalhados pelos oceanos, somando mais de um milhão e quatrocentos mil quilômetros de fibra óptica. "
            "Dentro de cada cabo existem pares de fios de vidro mais finos que um fio de cabelo, por onde pulsos de laser transmitem terabits de informação por segundo. "
            "Para evitar que o sinal perca força no meio do Atlântico ou do Pacífico, repetidores ópticos instalados a cada sessenta ou oitenta quilômetros amplificam a luz usando energia elétrica enviada pelas pontas em terra firme, com tensões que passam de dez mil volts.\n\n"
            "Capítulo dois: por que Fortaleza é uma das capitais da internet mundial. "
            "Se você olhar o mapa global de cabos submarinos, vai notar um ponto luminoso impressionante no Nordeste do Brasil: Fortaleza. "
            "Por causa da sua posição geográfica privilegiada, sendo um dos pontos da América do Sul mais próximos da América do Norte, da Europa e da África, a capital cearense recebe mais de uma dúzia de cabos internacionais gigantescos, além de hubs importantes em Santos e no Rio de Janeiro. "
            "Quando você acessa um servidor fora do Brasil, há uma chance enorme de os seus pacotes de dados passarem fisicamente por uma dessas estações litorâneas antes de cruzar o Atlântico.\n\n"
            "Capítulo três: quem realmente rompe os cabos no oceano. "
            "Muita gente já ouviu histórias de tubarões mordendo cabos submarinos, mas na prática ataques de animais representam uma fração minúscula dos incidentes. "
            "Os verdadeiros vilões respondem por cerca de setenta por cento das falhas: âncoras de navios cargueiros arrastadas em águas rasas e redes de pesca de arrasto industrial. "
            "Em áreas próximas à costa, os cabos recebem camadas grossas de armadura de aço e chegam a ser enterrados sob a areia por arados submarinos. "
            "Quando ocorre um rompimento, o tráfego é redirecionado automaticamente por outras rotas em milissegundos, enquanto navios de reparo especializados partem para içar o cabo, fundir as fibras no convés e devolvê-lo ao leito marinho.\n\n"
            "Capítulo quatro: a nova pressão da inteligência artificial. "
            "Durante décadas, esses cabos foram construídos principalmente por consórcios de empresas de telecomunicações. Hoje, quem mais financia e constrói novos cabos submarinos no mundo são as próprias gigantes de tecnologia e nuvem, como Google, Meta, Microsoft e Amazon. "
            "O motivo é a sincronização constante entre mega data centers de inteligência artificial espalhados por vários continentes. "
            "Essa mesma explosão de dados está empurrando a infraestrutura para o próximo salto: conectar cabos submarinos de altíssima capacidade diretamente a parques de servidores alimentados por fontes contínuas, incluindo grandes contratos de energia limpa e reatores nucleares dedicados.\n\n"
            "Capítulo cinco: a fragilidade invisível do mundo conectado. "
            "Entender que a internet depende de vidro no fundo do mar, estações costeiras e megawatts de energia muda completamente a forma como enxergamos o mundo digital. "
            "Por trás de cada toque leve na tela do seu celular existe uma sinfonia gigantesca de engenharia naval, óptica e elétrica trabalhando sem parar. "
            "Você já sabia que cidades como Fortaleza conectam quase toda a América do Sul ao resto da internet mundial? Deixe seu comentário e inscreva-se no Subsolo Tech para mais mergulhos nos bastidores da tecnologia."
        ),
    },
]


def _normalizar_texto(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", texto.lower())
        if not unicodedata.combining(c)
    )
    return re.sub(r"[^a-z0-9\s]", " ", sem_acento)


def _tokens_significativos(texto: str) -> set[str]:
    return {
        tok for tok in _normalizar_texto(texto).split()
        if len(tok) >= 3 and tok not in _STOPWORDS
    }


def _titulos_muito_parecidos(titulo_a: str, titulo_b: str) -> bool:
    ta = _tokens_significativos(titulo_a)
    tb = _tokens_significativos(titulo_b)
    if not ta or not tb:
        return False
    inter = len(ta & tb)
    menor = min(len(ta), len(tb))
    return (inter / max(1, menor)) >= 0.55


def _carregar_historico_temas() -> dict[str, Any]:
    if HISTORICO_TEMAS_PATH.exists():
        try:
            dados = json.loads(HISTORICO_TEMAS_PATH.read_text(encoding="utf-8"))
            if isinstance(dados, dict):
                return dados
        except Exception:
            pass
    return {"recentes_ids": [], "recentes_pilares": [], "recentes_titulos": []}


def _salvar_historico_temas(
    tema_id: str,
    pilar: str,
    titulo: str,
    limite: int = 10,
) -> None:
    hist = _carregar_historico_temas()
    ids = [str(x) for x in hist.get("recentes_ids", []) if x]
    pilares = [str(x) for x in hist.get("recentes_pilares", []) if x]
    titulos = [str(x) for x in hist.get("recentes_titulos", []) if x]

    ids = ([tema_id] + [x for x in ids if x != tema_id])[:limite]
    pilares = ([pilar] + pilares)[:limite]
    titulos = ([titulo] + [x for x in titulos if x != titulo])[: max(limite * 2, 20)]

    HISTORICO_TEMAS_PATH.parent.mkdir(parents=True, exist_ok=True)
    HISTORICO_TEMAS_PATH.write_text(
        json.dumps(
            {
                "atualizado_em": datetime.now(timezone.utc).isoformat(),
                "recentes_ids": ids,
                "recentes_pilares": pilares,
                "recentes_titulos": titulos,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _selecionar_do_catalogo(
    formato: str,
    titulos_ja_usados: list[str],
    quarentena: int,
) -> dict[str, str] | None:
    catalogo = CATALOGO_SHORTS_V5 if formato == "shorts" else CATALOGO_LONGOS_V5
    hist = _carregar_historico_temas()
    ids_recentes = set(str(x) for x in hist.get("recentes_ids", [])[:quarentena])
    pilares_recentes = [str(x) for x in hist.get("recentes_pilares", [])]
    ultimo_pilar = pilares_recentes[0] if pilares_recentes else ""

    todos_titulos_bloqueados = list(titulos_ja_usados) + [
        str(x) for x in hist.get("recentes_titulos", [])
    ]

    # 1ª passada: fora da quarentena, pilar diferente do último e sem similaridade de título
    for item in catalogo:
        if item["id"] in ids_recentes:
            continue
        if ultimo_pilar and item["pilar"] == ultimo_pilar:
            continue
        if any(_titulos_muito_parecidos(item["titulo"], t) for t in todos_titulos_bloqueados):
            continue
        return item

    # 2ª passada: fora da quarentena (mesmo se pilar repetir) e sem similaridade exata
    for item in catalogo:
        if item["id"] in ids_recentes:
            continue
        if any(_titulos_muito_parecidos(item["titulo"], t) for t in titulos_ja_usados):
            continue
        return item

    # 3ª passada: recicla o mais antigo fora de titulos_ja_usados exatos
    ids_ordem = [str(x) for x in hist.get("recentes_ids", [])]
    ordenado = sorted(
        catalogo,
        key=lambda it: ids_ordem.index(it["id"]) if it["id"] in ids_ordem else 999,
        reverse=True,
    )
    for item in ordenado:
        if item["titulo"] not in titulos_ja_usados:
            return item

    return ordenado[0] if ordenado else None


def _extrair_json_resposta(texto: str) -> dict[str, Any] | None:
    if not texto:
        return None
    limpo = texto.strip()
    limpo = re.sub(r"^```(?:json)?\s*", "", limpo)
    limpo = re.sub(r"\s*```$", "", limpo)
    inicio = limpo.find("{")
    fim = limpo.rfind("}")
    if inicio == -1 or fim == -1 or fim <= inicio:
        return None
    try:
        obj = json.loads(limpo[inicio : fim + 1])
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _chamar_llm_roteiro(
    cfg: dict[str, Any],
    formato: str,
    titulos_bloqueados: list[str],
    ultimo_pilar: str,
) -> dict[str, str] | None:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if not gemini_key and not groq_key:
        return None

    roteiro_cfg = cfg.get("roteiro", {})
    diretrizes = str(roteiro_cfg.get("diretrizes", ""))
    eh_short = formato == "shorts"
    alvo_palavras = "115 a 145 palavras (40 a 52 segundos)" if eh_short else "650 a 820 palavras (5 a 6 minutos em 5 capítulos)"
    sufixo_titulo = "Termine o título com #Shorts." if eh_short else "Não coloque #Shorts no título."

    prompt = (
        f"Você é o roteirista chefe do canal Subsolo Tech (YouTube Brasil).\n"
        f"Formato: {'SHORT vertical' if eh_short else 'VÍDEO LONGO horizontal 16:9'}.\n"
        f"Extensão obrigatória da narração: {alvo_palavras}.\n"
        f"Diretrizes editoriais: {diretrizes}\n"
        f"Evite repetir o pilar recente: '{ultimo_pilar}'.\n"
        f"NUNCA repita ou faça variações destes títulos já publicados: {titulos_bloqueados[:15]}\n"
        f"{sufixo_titulo}\n"
        f"Responda APENAS com um JSON válido contendo as chaves: "
        f'"pilar", "titulo", "texto_thumb" (2 a 4 palavras em CAIXA ALTA), "descricao", "narracao".'
    )

    resposta_txt = ""
    if gemini_key:
        try:
            import urllib.request

            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_key}"
            payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            cands = data.get("candidates", [])
            if isinstance(cands, list) and cands:
                parts = cands[0].get("content", {}).get("parts", [])
                if isinstance(parts, list) and parts:
                    resposta_txt = str(parts[0].get("text", ""))
        except Exception as e:
            print(f"[AVISO] Falha Gemini API no gerador_roteiro v5: {e}")

    if not resposta_txt and groq_key:
        try:
            import urllib.request

            url = "https://api.groq.com/openai/v1/chat/completions"
            payload = json.dumps(
                {
                    "model": "llama-3.3-70b-versatile",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {groq_key}",
                },
            )
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            choices = data.get("choices", [])
            if isinstance(choices, list) and choices:
                resposta_txt = str(choices[0].get("message", {}).get("content", ""))
        except Exception as e:
            print(f"[AVISO] Falha Groq API no gerador_roteiro v5: {e}")

    parsed = _extrair_json_resposta(resposta_txt)
    if not parsed:
        return None

    titulo = str(parsed.get("titulo", "")).strip()
    narracao = str(parsed.get("narracao", "")).strip()
    descricao = str(parsed.get("descricao", "")).strip() or titulo
    texto_thumb = str(parsed.get("texto_thumb", "")).strip() or " ".join(titulo.split()[:3]).upper()
    pilar = str(parsed.get("pilar", "mega_infra")).strip()

    if not titulo or not narracao:
        return None

    return {
        "id": f"llm_{_normalizar_texto(titulo)[:32].replace(' ', '_')}",
        "pilar": pilar,
        "titulo": titulo,
        "texto_thumb": texto_thumb,
        "descricao": descricao,
        "narracao": narracao,
    }


def gerar_roteiro_automatico(
    cfg: dict[str, Any],
    formato: str = "shorts",
    titulos_ja_usados: list[str] | None = None,
) -> tuple[str | None, str | None, str | None, str | None]:
    """
    Retorna (titulo, texto_narracao, descricao_unica, texto_thumb) compatível com main.py.
    """
    usados = list(titulos_ja_usados or [])
    roteiro_cfg = cfg.get("roteiro", {})
    quarentena = int(roteiro_cfg.get("quarentena_temas", 10))
    min_palavras_longo = int(roteiro_cfg.get("min_palavras_longo", 480))
    min_palavras_short = int(roteiro_cfg.get("min_palavras_short", 95))
    usar_catalogo_prioritario = bool(roteiro_cfg.get("usar_catalogo_prioritario", True))

    hist = _carregar_historico_temas()
    pilares_recentes = [str(x) for x in hist.get("recentes_pilares", [])]
    ultimo_pilar = pilares_recentes[0] if pilares_recentes else ""

    escolhido: dict[str, str] | None = None

    # Se catálogo prioritário está ativo, usa primeiro episódios inéditos do catálogo v5
    if usar_catalogo_prioritario:
        ids_recentes = set(str(x) for x in hist.get("recentes_ids", [])[:quarentena])
        catalogo = CATALOGO_SHORTS_V5 if formato == "shorts" else CATALOGO_LONGOS_V5
        tem_inedito = any(
            it["id"] not in ids_recentes
            and not any(_titulos_muito_parecidos(it["titulo"], t) for t in usados)
            for it in catalogo
        )
        if tem_inedito:
            escolhido = _selecionar_do_catalogo(formato, usados, quarentena)

    # Caso contrário, tenta LLM com travas rígidas de tamanho e anti-repetição
    if not escolhido:
        todos_bloqueados = usados + [str(x) for x in hist.get("recentes_titulos", [])]
        cand_llm = _chamar_llm_roteiro(cfg, formato, todos_bloqueados, ultimo_pilar)
        if cand_llm:
            palavras = len(cand_llm["narracao"].split())
            min_req = min_palavras_short if formato == "shorts" else min_palavras_longo
            repetido = any(_titulos_muito_parecidos(cand_llm["titulo"], t) for t in todos_bloqueados)
            if palavras >= min_req and not repetido:
                escolhido = cand_llm
            else:
                print(
                    f"[GUARD v5] Roteiro LLM rejeitado (palavras={palavras}, min={min_req}, repetido={repetido}). "
                    "Usando catálogo editorial Mega-Tech v5."
                )

    if not escolhido:
        escolhido = _selecionar_do_catalogo(formato, usados, quarentena)

    if not escolhido:
        return None, None, None, None

    _salvar_historico_temas(
        tema_id=escolhido["id"],
        pilar=escolhido["pilar"],
        titulo=escolhido["titulo"],
        limite=quarentena,
    )

    print(
        f"[ROTEIRO v5] Pilar: {escolhido['pilar']} | Palavras: {len(escolhido['narracao'].split())} | "
        f"Título: {escolhido['titulo']}"
    )
    return (
        escolhido["titulo"],
        escolhido["narracao"],
        escolhido["descricao"],
        escolhido["texto_thumb"],
    )
