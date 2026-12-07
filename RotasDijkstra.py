#bibliotecas usadas
import copy #biblioteca que cria uma cópia da rede para simular falhas
import heapq #biblioteca utilizada para colocar nós na fila e retirar o de menor distâncias
import math #biblioteca para calcular a distancia entre os pontos dos equipamentos
import os #usada para salvar as imagens geradas na pasta do projeto
from itertools import islice #usada para pecorrer sequencias

import matplotlib

MOSTRAR_JANELA = True
if not MOSTRAR_JANELA:
    matplotlib.use("Agg")  

import matplotlib.pyplot as plt #biblioteca que desenha os gráficos e salva os pngs
import networkx as nx #biblioteca do grafo

PASTA = os.path.dirname(os.path.abspath(__file__))


CORES = {"gateway": "orange", "roteador": "lightblue",
         "switch": "lightgreen", "dispositivo": "lightgray"}


# Classe de equipamento da rede, possui nome, coordenadas e tipo específico
class Roteador:
    def __init__(self, nome, x, y, tipo="roteador"):
        self.nome = nome
        self.x = x
        self.y = y
        self.tipo = tipo  # "gateway", "roteador", "switch" ou "dispositivo"
        self.ativo = True

    # Distância em (em metros) até outro equipamento
    def distancia_ponto(self, outro):
        return math.dist((self.x, self.y), (outro.x, outro.y))


# A rede: guarda os equipamentos e o grafo do NetworkX (nós = equipamentos, arestas = links)
class RedeMalha:
    def __init__(self, tamanho_pacote=1):
        self.grafo = nx.Graph()
        self.roteadores = {}                  # nome: objeto Roteador
        self.tamanho_pacote = tamanho_pacote  # em MB

    # Função que coloca um equipamento na rede (vira um nó do grafo, com tipo e posição)
    def add_roteador(self, roteador):
        self.roteadores[roteador.nome] = roteador
        self.grafo.add_node(roteador.nome, tipo=roteador.tipo, pos=(roteador.x, roteador.y))

    # Custo de um link = latência + tempo para transmitir o pacote (tudo em ms)
    # tamanho (MB) * 8 = megabits; dividido pela banda (Mbps) = segundos; * 1000 = ms
    def _custo(self, latencia, banda):
        return latencia + self.tamanho_pacote * 8 / banda * 1000

    # Função que liga dois equipamentos.
    def conectar(self, nome_a, nome_b):
        d = self.roteadores[nome_a].distancia_ponto(self.roteadores[nome_b])
        latencia = 1 + 0.3 * d          # em ms
        banda = max(50, 1000 - 20 * d)  # em Mbps
        self.grafo.add_edge(nome_a, nome_b, distancia=d, latencia=latencia, banda=banda,
                            custo=self._custo(latencia, banda))

    # Função que forma a malha: liga gateway e roteadores que estão dentro do alcance (em metros)
    # Alcance médio = malha parcial; alcance grande = malha total
    def gerar_malha(self, alcance_m):
        nomes = [n for n, r in self.roteadores.items() if r.tipo in ("gateway", "roteador")]
        for i, a in enumerate(nomes):
            for b in nomes[i + 1:]:
                if self.roteadores[a].distancia_ponto(self.roteadores[b]) <= alcance_m:
                    self.conectar(a, b)

    # A Função troca o tamanho do pacote e recalcula o custo de todos os links
    def atualizar_pacote(self, tamanho_pacote):
        self.tamanho_pacote = tamanho_pacote
        for _, _, dados in self.grafo.edges(data=True):
            dados["custo"] = self._custo(dados["latencia"], dados["banda"])

    # Melhor rota pelo NetworkX. Se não existir caminho, devolve (None, None)
    def melhor_rota(self, origem, destino, peso="custo"):
        try:
            custo, caminho = nx.single_source_dijkstra(self.grafo, origem, destino, weight=peso)
            return caminho, custo
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None, None

    # As r melhores rotas (da mais barata para a mais cara). Se houver menos de r, devolve as que existem
    def rotas_alternativas(self, origem, destino, r=3, peso="custo"):
        try:
            gerador = nx.shortest_simple_paths(self.grafo, origem, destino, weight=peso)
            return [(c, nx.path_weight(self.grafo, c, peso)) for c in islice(gerador, r)]
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return []

    # Tabela de roteamento: custo e caminho da origem até todos os outros equipamentos
    def tabela_roteamento(self, origem, peso="custo"):
        return nx.single_source_dijkstra(self.grafo, origem, weight=peso)

    # Cópia da rede (mesmos equipamentos, grafo independente), usada para as simulações de falha
    def copiar(self):
        nova = copy.copy(self)
        nova.grafo = self.grafo.copy()
        return nova

    # Função que simula a queda de um link: devolve uma cópia da rede sem ele 
    def com_link_falho(self, nome_a, nome_b):
        nova = self.copiar()
        nova.grafo.remove_edge(nome_a, nome_b)
        return nova

    # Simula a queda de um equipamento: devolve uma cópia da rede sem ele
    def com_roteador_falho(self, nome):
        nova = self.copiar()
        nova.grafo.remove_node(nome)
        return nova

    # Indicadores da topologia, calculados pelo NetworkX
    def analisar(self):
        G = self.grafo
        conexa = nx.is_connected(G)  # todos os equipamentos se alcançam?
        return {
            "links": G.number_of_edges(),
            "densidade": round(nx.density(G), 2),  # 1.0 = todos ligados com todos
            "conexa": conexa,
            # quantos links precisam cair para a rede se partir em duas
            "conectividade_de_links": nx.edge_connectivity(G) if conexa else 0,
            "custo_medio_rotas_ms": round(nx.average_shortest_path_length(G, weight="custo"), 1) if conexa else None,
            # equipamentos e links que, se caírem, isolam parte da rede
            "roteadores_criticos": list(nx.articulation_points(G)),
            "links_criticos": list(nx.bridges(G)),
        }

    # Função que desenha a rede com um painel por rota; a rota fica em vermelho com o custo de cada link
    def desenhar_rotas(self, rotas, titulo, arquivo):
        G = self.grafo
        pos = nx.get_node_attributes(G, "pos")
        cores = [CORES.get(G.nodes[n]["tipo"], "lightblue") for n in G.nodes]
        nomes_nos = {n: n.replace(" ", "\n") for n in G.nodes}  

        fig, eixos = plt.subplots(1, len(rotas), figsize=(7 * len(rotas), 6))
        if len(rotas) == 1:
            eixos = [eixos]

        for i, (ax, (caminho, custo)) in enumerate(zip(eixos, rotas), start=1):
            links_da_rota = list(zip(caminho, caminho[1:]))
            nx.draw_networkx_edges(G, pos, ax=ax, edge_color="lightgray", width=1)                    # todos os links
            nx.draw_networkx_edges(G, pos, ax=ax, edgelist=links_da_rota, edge_color="red", width=3)  # a rota
            nx.draw_networkx_nodes(G, pos, ax=ax, node_color=cores, node_size=2300, edgecolors="gray")
            nx.draw_networkx_labels(G, pos, labels=nomes_nos, font_size=7, ax=ax)
            custos_links = {(a, b): f"{G[a][b]['custo']:.0f} ms" for a, b in links_da_rota}
            nx.draw_networkx_edge_labels(G, pos, edge_labels=custos_links, font_size=8,
                                         font_color="red", ax=ax)
            ax.set_title(f"Rota {i}: {custo:.1f} ms", fontsize=11)
            ax.margins(0.15)
            ax.axis("off")

        fig.suptitle(titulo, fontsize=13)
        fig.tight_layout()
        fig.savefig(os.path.join(PASTA, arquivo), dpi=130)
        if not MOSTRAR_JANELA:
            plt.close(fig)  


# Aplicação do algoritmo de Dijkstra, escrito à mão: sempre expande o nó de menor distância conhecida
class Dijkstra:
    def __init__(self, grafo, no_inicio, no_fim, peso="custo"):
        self.grafo = grafo                       # um nx.Graph
        self.no_inicio = no_inicio
        self.no_fim = no_fim
        self.peso = peso                         # atributo da aresta usado como custo
        self.distancias = {no_inicio: 0}         # menor distância conhecida até cada nó
        self.nos_anteriores = {}                 # de onde cada nó foi alcançado (para montar o caminho)
        self.fila_prioridade = [(0, no_inicio)]  # fila ordenada pela distância (heapq)
        self.visitados = set()                   # nós já finalizados
        self._calcular_caminho_mais_curto()

    def _calcular_caminho_mais_curto(self):
        while self.fila_prioridade:
            # pega o nó mais próximo ainda não finalizado
            distancia_atual, no_atual = heapq.heappop(self.fila_prioridade)

            if no_atual == self.no_fim:  # chegou ao destino, pode parar
                break
            if no_atual in self.visitados:
                continue
            self.visitados.add(no_atual)

            # olha cada vizinho: se passar por este nó for mais barato, atualiza
            for vizinho, dados in self.grafo[no_atual].items():
                if vizinho not in self.visitados:
                    nova_distancia = distancia_atual + dados[self.peso]
                    if vizinho not in self.distancias or nova_distancia < self.distancias[vizinho]:
                        self.distancias[vizinho] = nova_distancia
                        self.nos_anteriores[vizinho] = no_atual
                        heapq.heappush(self.fila_prioridade, (nova_distancia, vizinho))

    # Monta o caminho andando de trás para frente, do destino até a origem
    def obter_caminho(self):
        if self.no_fim not in self.distancias:
            return None  # sem rota
        caminho = [self.no_fim]
        while caminho[-1] != self.no_inicio:
            caminho.append(self.nos_anteriores[caminho[-1]])
        return caminho[::-1]

    def obter_distancia(self):
        return self.distancias.get(self.no_fim)


# Monta a rede do exemplo: malha entre gateway e roteadores, e uma árvore (switch -> PC) abaixo de um deles
def montar_rede(alcance_m, pacote_mb=1):
    rede = RedeMalha(pacote_mb)
    rede.add_roteador(Roteador("Gateway", 0, 0, "gateway"))
    rede.add_roteador(Roteador("LabCircuitos", 12, 9))
    rede.add_roteador(Roteador("LabProg", 20, 8))
    rede.add_roteador(Roteador("Administracao", 30, 10))
    rede.add_roteador(Roteador("Auditório", 40, 0))
    rede.gerar_malha(alcance_m)  # só gateway e roteadores entram na malha

    rede.add_roteador(Roteador("Switch LabCircuitos", 12, 15, "switch"))
    rede.add_roteador(Roteador("PC LabCircuitos", 12, 21, "dispositivo"))
    rede.conectar("LabCircuitos", "Switch LabCircuitos")
    rede.conectar("Switch LabCircuitos", "PC LabCircuitos")
    return rede


# Gráfico de linha: cada linha é uma rota; as linhas grossas são as que vencem em algum tamanho
def grafico_tamanho_pacote(origem, destino, arquivo="grafico_tamanho_pacote.png"):
    tamanhos = [0.001, 0.01, 0.1, 1, 10, 100]  # em MB (de voz até arquivo grande)
    fig, eixos = plt.subplots(1, 2, figsize=(15, 6), sharey=True)

    for ax, (nome, alcance) in zip(eixos, [("Malha parcial", 25), ("Malha total", 100)]):
        rede = montar_rede(alcance)

        # rotas candidatas: as 3 melhores de cada tamanho de pacote, sem repetir
        candidatas = []
        for mb in tamanhos:
            rede.atualizar_pacote(mb)
            for caminho, _ in rede.rotas_alternativas(origem, destino, r=3):
                if caminho not in candidatas:
                    candidatas.append(caminho)

        # custo de cada candidata em cada tamanho, e qual rota vence em cada tamanho
        custos = {tuple(c): [] for c in candidatas}
        vencedoras = []
        for mb in tamanhos:
            rede.atualizar_pacote(mb)
            for c in candidatas:
                custos[tuple(c)].append(nx.path_weight(rede.grafo, c, "custo"))
            vencedoras.append(rede.melhor_rota(origem, destino)[0])

        for c in candidatas:
            vence = c in vencedoras
            ax.plot(tamanhos, custos[tuple(c)], marker="o",
                    linewidth=3 if vence else 1.2, alpha=1 if vence else 0.55,
                    label=" → ".join(c) + ("  (melhor em algum tamanho)" if vence else ""))

        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_title(nome)
        ax.set_xlabel("Tamanho do pacote (MB, escala log)")
        ax.grid(True, which="both", alpha=0.3)
        ax.legend(fontsize=7, loc="upper left")

    eixos[0].set_ylabel("Custo da rota (ms, escala log)")
    fig.suptitle(f"Custo das rotas de {origem} a {destino} conforme o tipo de tráfego")
    fig.tight_layout()
    fig.savefig(os.path.join(PASTA, arquivo), dpi=130)
    if not MOSTRAR_JANELA:
        plt.close(fig)
    return arquivo



SAIDA = []


def imprimir(texto=""):
    print(texto)
    SAIDA.append(texto)



def linha(rotulo, valor):
    imprimir(f"   {rotulo:<34}{valor}")


# Formata uma rota: "A -> B -> C  (43.0 ms)", ou "sem rota" se não existir caminho
def formatar_rota(caminho, custo):
    return f"{' -> '.join(caminho)}  ({custo:.1f} ms)" if caminho else "sem rota"



def relatorio(nome, alcance, origem, destino):
    rede = montar_rede(alcance)
    imprimir(f"\n{nome.upper()} - {rede.grafo.number_of_edges()} links")

    # 1) Indicadores da topologia
    analise = rede.analisar()
    imprimir("\n1) Análise da topologia")
    linha("Links", analise["links"])
    linha("Densidade (1.0 = todos ligados)", analise["densidade"])
    linha("Rede conexa", "sim" if analise["conexa"] else "não")
    linha("Conectividade de links", analise["conectividade_de_links"])
    linha("Custo médio das rotas", f"{analise['custo_medio_rotas_ms']} ms")
    linha("Roteadores críticos", ", ".join(analise["roteadores_criticos"]) or "nenhum")
    linha("Links críticos", "; ".join(f"{a} - {b}" for a, b in analise["links_criticos"]) or "nenhum")

    # 2) Melhor rota e validação do Dijkstra manual contra o NetworkX
    caminho, custo = rede.melhor_rota(origem, destino)
    imprimir(f"\n2) Melhor rota ({origem} -> {destino})")
    imprimir(f"   {formatar_rota(caminho, custo)}")
    manual = Dijkstra(rede.grafo, origem, destino)
    ok = math.isclose(manual.obter_distancia(), custo)
    imprimir(f"   Validação: Dijkstra manual {manual.obter_distancia():.1f} ms | "
             f"NetworkX {custo:.1f} ms | {'OK' if ok else 'DIFERENTE'}")
    assert ok, "Dijkstra manual difere do NetworkX!"

    # 3) As 3 melhores rotas
    rotas = rede.rotas_alternativas(origem, destino, r=3)
    imprimir("\n3) Rotas alternativas")
    for i, (c, v) in enumerate(rotas, start=1):
        imprimir(f"   Rota {i}: {formatar_rota(c, v)}")

    # 4) Tabela de roteamento: de {origem} até cada equipamento
    distancias, caminhos = rede.tabela_roteamento(origem)
    imprimir(f"\n4) Tabela de roteamento a partir de {origem}")
    imprimir(f"   {'Destino':<22}{'Custo (ms)':>10}   Caminho")
    for no, d in sorted(distancias.items(), key=lambda item: item[1]):
        if no != origem:
            imprimir(f"   {no:<22}{d:>10.1f}   {' -> '.join(caminhos[no])}")

    # 5) Falha de links: derruba, um de cada vez, cada link da melhor rota e recalcula
    imprimir("\n5) Falha de cada link da melhor rota")
    custos_falha = []
    for a, b in zip(caminho, caminho[1:]):
        c2, custo2 = rede.com_link_falho(a, b).melhor_rota(origem, destino)
        custos_falha.append(custo2)
        imprimir(f"   {a} - {b} caiu: {formatar_rota(c2, custo2)}")

    # 6) Falha de roteadores: derruba, um de cada vez, cada equipamento intermediário da melhor rota
    imprimir("\n6) Falha de cada equipamento intermediário da melhor rota")
    intermediarios = caminho[1:-1]
    for no in intermediarios:
        c2, custo2 = rede.com_roteador_falho(no).melhor_rota(origem, destino)
        imprimir(f"   {no} caiu: {formatar_rota(c2, custo2)}")
    if not intermediarios:
        imprimir("   A rota é direta, sem equipamentos intermediários")

    # 7) Desenho das 3 rotas
    arquivo = f"rotas_{nome.lower().replace(' ', '_')}.png"
    rede.desenhar_rotas(rotas, f"{nome}: {origem} -> {destino}", arquivo)
    imprimir(f"\n7) Desenho das rotas salvo em: {arquivo}")

    sem_rota = any(c is None for c in custos_falha)
    return {
        "Links": analise["links"],
        "Densidade": analise["densidade"],
        "Custo médio das rotas (ms)": analise["custo_medio_rotas_ms"],
        "Melhor rota (ms)": f"{custo:.1f}",
        "Rotas alternativas encontradas": len(rotas),
        "Pior custo após falha de link (ms)": "sem rota" if sem_rota else f"{max(custos_falha):.1f}",
    }


# Efeito do tipo de tráfego: pacote pequeno (voz) x pacote grande (arquivo)
def relatorio_trafego(topologias, origem, destino):
    imprimir("\nTIPO DE TRÁFEGO (melhor rota conforme o tamanho do pacote)")
    for nome, alcance in topologias:
        rede = montar_rede(alcance)
        imprimir(f"\n   {nome}")
        for tipo, mb in [("Voz (0.001 MB)", 0.001), ("Arquivo (100 MB)", 100)]:
            rede.atualizar_pacote(mb)
            c, v = rede.melhor_rota(origem, destino)
            imprimir(f"      {tipo:<18}{formatar_rota(c, v)}")


# Tabela final comparando as duas topologias lado a lado
def resumo_comparativo(resumos):
    nomes = list(resumos)
    imprimir("\nRESUMO COMPARATIVO")
    imprimir(f"   {'Indicador':<38}" + "".join(f"{n:>16}" for n in nomes))
    for indicador in resumos[nomes[0]]:
        valores = "".join(f"{str(resumos[n][indicador]):>16}" for n in nomes)
        imprimir(f"   {indicador:<38}{valores}")


# testando
if __name__ == "__main__":
    ORIGEM, DESTINO = "Gateway", "Auditório"
    TOPOLOGIAS = [("Malha parcial", 25), ("Malha total", 100)]  # (nome, alcance em metros)

    resumos = {}
    for nome, alcance in TOPOLOGIAS:
        resumos[nome] = relatorio(nome, alcance, ORIGEM, DESTINO)

    relatorio_trafego(TOPOLOGIAS, ORIGEM, DESTINO)

    arquivo = grafico_tamanho_pacote(ORIGEM, DESTINO)
    imprimir(f"\nGRÁFICO DE LINHA (custo das rotas x tamanho do pacote) salvo em: {arquivo}")

    resumo_comparativo(resumos)


    with open(os.path.join(PASTA, "resultados.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SAIDA) + "\n")
    print("\nResultados salvos em: resultados.txt")

   
    if MOSTRAR_JANELA:
        plt.show()