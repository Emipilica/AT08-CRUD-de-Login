"""Implementação mínima em memória da API do Firestore usada pelo projeto.

Serve apenas para os testes automatizados (sem rede e sem credenciais).
"""
import copy


class FakeDocumentSnapshot:
    def __init__(self, id_, dados):
        self.id = id_
        self._dados = dados

    @property
    def exists(self):
        return self._dados is not None

    def to_dict(self):
        return None if self._dados is None else copy.deepcopy(self._dados)


class FakeDocumentReference:
    def __init__(self, colecao, id_):
        self._colecao = colecao
        self.id = id_

    def get(self):
        return FakeDocumentSnapshot(self.id, self._colecao.dados.get(self.id))

    def set(self, dados):
        self._colecao.dados[self.id] = copy.deepcopy(dados)

    def create(self, dados):
        if self.id in self._colecao.dados:
            raise RuntimeError("Documento já existe")
        self.set(dados)

    def update(self, campos):
        if self.id not in self._colecao.dados:
            raise LookupError("NOT_FOUND")
        self._colecao.dados[self.id].update(copy.deepcopy(campos))

    def delete(self):
        self._colecao.dados.pop(self.id, None)


class FakeQuery:
    def __init__(self, colecao, filtros=(), limite=None):
        self._colecao = colecao
        self._filtros = filtros
        self._limite = limite

    def where(self, campo, operador, valor):
        assert operador == "==", "Somente igualdade é suportada no fake"
        return FakeQuery(self._colecao, self._filtros + ((campo, valor),), self._limite)

    def limit(self, quantidade):
        return FakeQuery(self._colecao, self._filtros, quantidade)

    def stream(self):
        encontrados = 0
        for id_, dados in list(self._colecao.dados.items()):
            if all(dados.get(campo) == valor for campo, valor in self._filtros):
                yield FakeDocumentSnapshot(id_, copy.deepcopy(dados))
                encontrados += 1
                if self._limite is not None and encontrados >= self._limite:
                    return


class FakeCollection(FakeQuery):
    def __init__(self, dados=None):
        self.dados = dados if dados is not None else {}
        super().__init__(self)

    def document(self, id_):
        return FakeDocumentReference(self, str(id_))


class FakeBatch:
    def __init__(self):
        self._operacoes = []

    def set(self, referencia, dados):
        self._operacoes.append((referencia, dados))

    def commit(self):
        for referencia, dados in self._operacoes:
            referencia.set(dados)
        self._operacoes = []


class FakeFirestore:
    def __init__(self):
        self.colecoes = {}

    def collection(self, nome):
        return FakeCollection(self.colecoes.setdefault(nome, {}))

    def batch(self):
        return FakeBatch()
