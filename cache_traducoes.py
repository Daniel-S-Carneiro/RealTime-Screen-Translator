"""O cache das traduções em disco (04/12/2026).

A memória do tradutor (tradutor_engine.py) guarda até 5.000 linhas enquanto o app está
aberto. Este cache guarda as linhas num arquivo SQLite, para que elas continuem depois de
fechar o app e poupem a cota das chaves pagas.

- **Onde:** %LOCALAPPDATA%\\RealTimeScreenTranslator\\cache\\traducoes.sqlite3, como o
  Hy-MT2: em contas de empresa, o Windows copia o %APPDATA% pela rede. O arquivo guarda
  texto de jogos de terceiros, então nunca vai para o git; o desinstalador o apaga.
- **A chave** é (motor que traduziu, língua de origem, língua de destino, linha). A tradução
  de uma reserva fica com o nome da reserva: nunca volta como se fosse do motor escolhido.
- **O limite** é MAXIMO_LINHAS; as menos usadas saem primeiro. A coluna "uso" é a ordem do
  último uso (1, 2, 3...), e não a hora, que pode voltar para trás.
- **Quem grava** é uma thread só do cache, que junta os pedidos por INTERVALO_GRAVACAO
  segundos e grava de uma vez. A consulta roda na thread de quem traduz. Nada disso roda na
  thread da interface, exceto o ligar, o desligar e o apagar das configurações.
- **A versão** do formato vai no PRAGMA user_version. Um arquivo de outra versão recomeça
  vazio; ela sobe quando uma regra muda o texto guardado (como a do ponto final a mais).
- **Nenhum erro do disco chega à tela.** Um arquivo ilegível é renomeado para
  ".corrompido" e o cache recomeça; sem conseguir abrir nem assim, o app segue só com a
  memória.
"""

import os
import queue
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

PASTA_CACHE = (Path(os.environ.get("LOCALAPPDATA", Path.home()))
               / "RealTimeScreenTranslator" / "cache")
ARQUIVO_CACHE = PASTA_CACHE / "traducoes.sqlite3"

# Sobe quando o formato da tabela ou uma regra que muda o texto guardado mudar
VERSAO = 1
# Escolhido pelo dono do projeto em 04/12/2026. Com as linhas dos gabaritos (média de 31
# caracteres), 100 mil linhas ocupam cerca de 20 MB
MAXIMO_LINHAS = 100_000
# A thread de gravação junta os pedidos por até este tempo antes de gravar
INTERVALO_GRAVACAO = 1.0
# Ao fechar o app ou desligar o cache, quanto tempo esperar pela última gravação
ESPERA_AO_FECHAR = 2.0
# Quanto tempo o botão Apagar espera o arquivo ser esvaziado
ESPERA_AO_APAGAR = 10.0

# Os pedidos da fila: (tipo, chave, dado)
_GUARDAR = "guardar"  # dado = a tradução
_TOCAR = "tocar"  # a linha foi usada agora
_MARCO = "marco"  # dado = _Espera: grava o que veio antes e avisa
_APAGAR = "apagar"  # dado = _Espera: esvazia o arquivo e avisa
_FECHAR = "fechar"  # grava o que veio antes e fecha o arquivo
# Depois destes, a thread grava na hora, sem esperar o intervalo
_URGENTES = (_MARCO, _APAGAR, _FECHAR)

_CRIAR_TABELA = """
    CREATE TABLE traducoes (
        motor TEXT NOT NULL,
        origem TEXT NOT NULL,
        destino TEXT NOT NULL,
        texto TEXT NOT NULL,
        traducao TEXT NOT NULL,
        uso INTEGER NOT NULL,
        PRIMARY KEY (motor, origem, destino, texto)
    ) WITHOUT ROWID
"""
_CRIAR_INDICE = "CREATE INDEX traducoes_por_uso ON traducoes (uso)"
_ONDE_A_CHAVE = "motor = ? AND origem = ? AND destino = ? AND texto = ?"
# Os erros de um arquivo estragado ou que não é do SQLite
_ARQUIVO_ESTRAGADO = (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB)


@dataclass
class _Espera:
    """Um pedido que alguém espera a thread de gravação terminar."""

    feito: threading.Event = field(default_factory=threading.Event)
    ok: bool = False


class CacheTraducoes:
    """As traduções guardadas no disco, com a chave (motor, origem, destino, linha)."""

    def __init__(self, arquivo: Path = ARQUIVO_CACHE, maximo: int = MAXIMO_LINHAS,
                 ligado: bool = True) -> None:
        """Abre o arquivo (ou o cria) se ligado; desligado, não toca no disco."""
        self.arquivo = Path(arquivo)
        self.maximo = maximo
        # A conexão é usada pela thread de gravação e por quem consulta, um de cada vez
        self._trava = threading.Lock()
        self._conexao: Optional[sqlite3.Connection] = None
        self._fila: queue.Queue = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._total = 0  # linhas no arquivo
        self._ultimo_uso = 0
        if ligado:
            self.ligar(True)

    @property
    def ligado(self) -> bool:
        """True se o cache está lendo e gravando no disco."""
        return self._thread is not None

    def ligar(self, ligado: bool) -> None:
        """Liga ou desliga o cache (a caixa "Guardar as traduções no disco")."""
        if ligado and not self.ligado:
            self._abrir()
        elif not ligado and self.ligado:
            self.fechar()

    def consultar(self, chave: tuple) -> Optional[str]:
        """A tradução guardada desta chave, ou None."""
        with self._trava:
            if self._conexao is None or not self.ligado:
                return None
            try:
                linha = self._conexao.execute(
                    f"SELECT traducao FROM traducoes WHERE {_ONDE_A_CHAVE}", chave
                ).fetchone()
            except sqlite3.Error as erro:
                print(f"Aviso: não consegui ler o cache de traduções: {erro}")
                return None
        if linha is None:
            return None
        self.tocar(chave)
        return linha[0]

    def guardar(self, traducoes: dict) -> None:
        """Manda gravar as traduções, {chave: tradução}; a gravação acontece na thread."""
        if not self.ligado:
            return
        for chave, traducao in traducoes.items():
            self._fila.put((_GUARDAR, chave, traducao))

    def tocar(self, chave: tuple) -> None:
        """Marca a linha como usada agora, para ela não sair antes das outras."""
        if self.ligado:
            self._fila.put((_TOCAR, chave, None))

    def esperar_gravacao(self, espera: float = ESPERA_AO_FECHAR) -> bool:
        """Grava agora o que está na fila e espera. False se não terminou a tempo."""
        if not self.ligado:
            return True
        pedido = _Espera()
        self._fila.put((_MARCO, None, pedido))
        return pedido.feito.wait(espera)

    def apagar(self) -> bool:
        """Apaga todas as traduções guardadas. False se o disco não deixou."""
        if not self.ligado:
            return self._remover_arquivos(self._arquivos())
        pedido = _Espera()
        self._fila.put((_APAGAR, None, pedido))
        return pedido.feito.wait(ESPERA_AO_APAGAR) and pedido.ok

    def fechar(self, espera: float = ESPERA_AO_FECHAR) -> None:
        """Grava o que falta e fecha o arquivo; espera a thread por até `espera` segundos."""
        thread = self._thread
        if thread is None:
            return
        # Daqui em diante, guardar e tocar não põem mais nada na fila
        self._thread = None
        self._fila.put((_FECHAR, None, None))
        thread.join(espera)
        if thread.is_alive():
            print("Aviso: o cache de traduções não terminou de gravar a tempo.")

    def resumo(self) -> tuple:
        """(linhas guardadas, bytes no disco). Desligado, as linhas ficam None."""
        tamanho = 0
        for arquivo in self.arquivos_no_disco():
            try:
                tamanho += arquivo.stat().st_size
            except OSError:
                pass
        return (self._total if self.ligado else None), tamanho

    def arquivos_no_disco(self) -> list:
        """Os arquivos do cache que existem agora."""
        return [arquivo for arquivo in self._arquivos() if arquivo.exists()]

    def _arquivos(self) -> list:
        """O arquivo, os dois que o SQLite cria ao lado dele e o corrompido, se houver."""
        return [self.arquivo.with_name(self.arquivo.name + sufixo)
                for sufixo in ("", "-wal", "-shm", ".corrompido")]

    def _abrir(self) -> None:
        """Abre o arquivo e começa a thread de gravação; sem conseguir, fica desligado."""
        try:
            self.arquivo.parent.mkdir(parents=True, exist_ok=True)
            try:
                conexao = self._conectar()
            except sqlite3.DatabaseError as erro:
                # Só o arquivo estragado vai para o lado; "database is locked", por exemplo,
                # é outro app aberto usando o mesmo arquivo
                if erro.sqlite_errorcode not in _ARQUIVO_ESTRAGADO:
                    raise
                print(f"Aviso: o cache de traduções estava ilegível ({erro}); começando outro.")
                self._por_de_lado()
                conexao = self._conectar()
            self._total, self._ultimo_uso = conexao.execute(
                "SELECT COUNT(*), COALESCE(MAX(uso), 0) FROM traducoes"
            ).fetchone()
        except (OSError, sqlite3.Error) as erro:
            print(f"Aviso: sem cache de traduções no disco nesta sessão: {erro}")
            return
        with self._trava:
            self._conexao = conexao
        self._fila = queue.Queue()
        self._thread = threading.Thread(
            target=self._trabalhar, args=(conexao, self._fila), daemon=True,
            name="cache_traducoes",
        )
        self._thread.start()

    def _conectar(self) -> sqlite3.Connection:
        """Abre o SQLite; um arquivo novo ou de outra versão recomeça vazio."""
        conexao = sqlite3.connect(self.arquivo, check_same_thread=False)
        try:
            # WAL: quem lê não espera quem grava. NORMAL: o commit não espera o disco a
            # cada vez; uma queda de energia perde só as últimas linhas, sem estragar o arquivo
            conexao.execute("PRAGMA journal_mode = WAL")
            conexao.execute("PRAGMA synchronous = NORMAL")
            versao = conexao.execute("PRAGMA user_version").fetchone()[0]
            if versao != VERSAO:
                conexao.execute("DROP TABLE IF EXISTS traducoes")
                conexao.execute(_CRIAR_TABELA)
                conexao.execute(_CRIAR_INDICE)
                conexao.execute(f"PRAGMA user_version = {VERSAO}")
                conexao.commit()
                if versao:
                    conexao.execute("VACUUM")  # devolve o espaço da tabela antiga
        except sqlite3.Error:
            conexao.close()
            raise
        return conexao

    def _por_de_lado(self) -> None:
        """Troca um arquivo ilegível de nome, para o cache recomeçar sem perdê-lo de vista."""
        principal, wal, shm, corrompido = self._arquivos()
        os.replace(principal, corrompido)
        self._remover_arquivos([wal, shm])

    @staticmethod
    def _remover_arquivos(arquivos: list) -> bool:
        try:
            for arquivo in arquivos:
                arquivo.unlink(missing_ok=True)
        except OSError as erro:
            print(f"Aviso: não consegui apagar o cache de traduções: {erro}")
            return False
        return True

    def _trabalhar(self, conexao: sqlite3.Connection, fila: queue.Queue) -> None:
        """A thread de gravação: junta os pedidos por um instante e grava de uma vez."""
        while True:
            pedidos = [fila.get()]
            limite = time.monotonic() + INTERVALO_GRAVACAO
            while pedidos[-1][0] not in _URGENTES:
                restante = limite - time.monotonic()
                if restante <= 0:
                    break
                try:
                    pedidos.append(fila.get(timeout=restante))
                except queue.Empty:
                    break
            tipo, _, dado = pedidos[-1]
            if tipo == _APAGAR:
                # O que veio antes do Apagar não é gravado
                dado.ok = self._esvaziar(conexao)
            else:
                self._gravar(conexao, [p for p in pedidos if p[0] in (_GUARDAR, _TOCAR)])
            if tipo in (_MARCO, _APAGAR):
                dado.feito.set()
            elif tipo == _FECHAR:
                with self._trava:
                    conexao.close()
                    if self._conexao is conexao:
                        self._conexao = None
                return

    def _gravar(self, conexao: sqlite3.Connection, pedidos: list) -> None:
        """Grava as linhas novas e a ordem de uso; passando do máximo, as menos usadas saem."""
        novas: dict = {}
        usos: dict = {}
        for tipo, chave, traducao in pedidos:
            self._ultimo_uso += 1
            usos[chave] = self._ultimo_uso
            if tipo == _GUARDAR:
                novas[chave] = traducao
        if not usos:
            return
        with self._trava:
            try:
                with conexao:
                    conexao.executemany(
                        "INSERT OR REPLACE INTO traducoes VALUES (?, ?, ?, ?, ?, ?)",
                        [(*chave, traducao, usos[chave]) for chave, traducao in novas.items()],
                    )
                    conexao.executemany(
                        f"UPDATE traducoes SET uso = ? WHERE {_ONDE_A_CHAVE}",
                        [(uso, *chave) for chave, uso in usos.items() if chave not in novas],
                    )
                    if novas:
                        self._total = self._cortar(conexao)
            except sqlite3.Error as erro:
                print(f"Aviso: não consegui gravar no cache de traduções: {erro}")

    def _cortar(self, conexao: sqlite3.Connection) -> int:
        """Tira as linhas menos usadas que passam do máximo; devolve quantas ficaram."""
        total = conexao.execute("SELECT COUNT(*) FROM traducoes").fetchone()[0]
        excesso = total - self.maximo
        if excesso <= 0:
            return total
        conexao.execute(
            "DELETE FROM traducoes WHERE (motor, origem, destino, texto) IN ("
            "SELECT motor, origem, destino, texto FROM traducoes ORDER BY uso LIMIT ?)",
            (excesso,),
        )
        return total - excesso

    def _esvaziar(self, conexao: sqlite3.Connection) -> bool:
        """Apaga todas as linhas e reconstrói o arquivo, para o texto não ficar no disco."""
        with self._trava:
            try:
                with conexao:
                    conexao.execute("DELETE FROM traducoes")
                self._total = 0
                # Sem o VACUUM e o checkpoint, o texto apagado continuaria nas páginas
                # livres do arquivo e no -wal
                conexao.execute("VACUUM")
                conexao.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except sqlite3.Error as erro:
                print(f"Aviso: não consegui apagar o cache de traduções: {erro}")
                return False
        return self._remover_arquivos(self._arquivos()[3:])
