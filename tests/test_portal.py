"""Testes do Portal Saúde & Bem-Estar.

Execute na raiz do projeto:  python -m unittest discover -s tests -v
Não usa Firestore real: o cliente é substituído por FakeFirestore.
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

os.environ["SECRET_KEY"] = "chave-de-teste-com-tamanho-suficiente"
os.environ["MIGRAR_JSON_LEGADO"] = "0"
os.environ["WTF_CSRF_ENABLED"] = "0"

from config import firebase_config, settings  # noqa: E402
from fake_firestore import FakeFirestore  # noqa: E402

FAKE_DB = FakeFirestore()
firebase_config._db = FAKE_DB  # precisa vir antes de importar app

from app import create_app  # noqa: E402
from services import auth_service, saude_service, tracking_service  # noqa: E402

PNG_MINIMO = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG_MINIMO = b"\xff\xd8\xff\xe0" + b"\x00" * 64


class PortalTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta_uploads = Path(tempfile.mkdtemp())
        cls._uploads_original = settings.UPLOAD_BASE_DIR
        settings.UPLOAD_BASE_DIR = cls.pasta_uploads
        cls.app = create_app()
        cls.app.config["TESTING"] = True

    @classmethod
    def tearDownClass(cls):
        settings.UPLOAD_BASE_DIR = cls._uploads_original
        shutil.rmtree(cls.pasta_uploads, ignore_errors=True)

    def setUp(self):
        FAKE_DB.colecoes.clear()
        self.client = self.app.test_client()

    def cadastrar(self, email="ana@example.com", senha="senha-forte-1", sexo="0", idade="30"):
        return self.client.post("/register", data={
            "nome": "Ana Teste", "email": email, "idade": idade, "sexo": sexo,
            "altura": "1.70", "senha": senha, "confirmar_senha": senha,
        })

    def entrar(self, email="ana@example.com", senha="senha-forte-1"):
        return self.client.post("/login", data={"email": email, "senha": senha})

    def preparar_usuario(self, email="ana@example.com"):
        self.cadastrar(email=email)
        return self.entrar(email=email)


class CalculosTest(unittest.TestCase):
    def test_imc_e_classificacao(self):
        self.assertEqual(saude_service.calcular_imc(70.5, 1.75), 23.02)
        self.assertEqual(saude_service.classificar_imc(23.02), "Normal")
        self.assertEqual(saude_service.classificar_imc(31), "Obesidade")

    def test_deurenberg_masculino_e_feminino(self):
        imc = saude_service.calcular_imc(70.5, 1.75)
        # 1,20 x 23,02 + 0,23 x 25 - 10,8 x 1 - 5,4
        self.assertEqual(saude_service.calcular_percentual_gordura(imc, 25, 1), 17.2)
        # 1,20 x 23,02 + 0,23 x 25 - 10,8 x 0 - 5,4
        self.assertEqual(saude_service.calcular_percentual_gordura(imc, 25, 0), 28.0)

    def test_faixa_peso_ideal(self):
        self.assertEqual(saude_service.faixa_peso_ideal(1.75), (56.7, 76.3))

    def test_classificacao_gordura_por_sexo(self):
        self.assertEqual(saude_service.classificar_gordura(5, 1), "Atlético")
        self.assertEqual(saude_service.classificar_gordura(15, 0), "Fitness")
        self.assertEqual(saude_service.classificar_gordura(25, 0), "Aceitável")
        self.assertEqual(saude_service.classificar_gordura(40, 0), "Obesidade")

    def test_leitura_aceita_virgula_e_valida_faixa(self):
        self.assertEqual(saude_service.ler_numero("70,5", "Peso", 20, 300), 70.5)
        with self.assertRaises(ValueError):
            saude_service.ler_numero("1000", "Peso", 20, 300)
        with self.assertRaises(ValueError):
            saude_service.ler_numero("abc", "Peso", 20, 300)

    def test_biometria_converte_sexo(self):
        self.assertEqual(saude_service.ler_biometria("25", "1", "1.75"), (25, 1, 1.75))
        self.assertEqual(saude_service.ler_biometria("25", "feminino", "1.6"), (25, 0, 1.6))
        with self.assertRaises(ValueError):
            saude_service.ler_biometria("25", "", "1.6")

    def test_progresso_de_meta_reducao_e_ganho(self):
        reducao = {"valor_alvo": 18.0, "valor_inicial": 26.0}
        self.assertEqual(saude_service.avaliar_meta(reducao, 22.0), (50.0, False))
        self.assertEqual(saude_service.avaliar_meta(reducao, 17.5), (100.0, True))

        ganho = {"valor_alvo": 70.0, "valor_inicial": 60.0}
        self.assertEqual(saude_service.avaliar_meta(ganho, 65.0), (50.0, False))

        sem_medicao = {"valor_alvo": 18.0, "valor_inicial": None}
        self.assertEqual(saude_service.avaliar_meta(sem_medicao, None), (0.0, False))


class NormalizacaoTest(unittest.TestCase):
    def test_documento_legado_vira_schema_atual(self):
        legado = {
            "id": 2, "nome": "Geovana", "email": "geo@gmail.com", "senha_hash": "h",
            "funcao": "admin", "excluido": False, "sexo": "feminino", "peso": 50.0,
            "foto_perfil": "static/uploads/usuario_2.png", "altura": 1.55, "idade": 16,
        }
        usuario = auth_service.normalizar_usuario("2", legado)
        self.assertEqual(usuario["user_id"], "2")
        self.assertEqual(usuario["role"], "admin")
        self.assertTrue(usuario["ativo"])
        self.assertEqual(usuario["sexo"], 0)
        for antigo in ("id", "funcao", "excluido", "peso", "foto_perfil"):
            self.assertNotIn(antigo, usuario)

    def test_migracao_do_json_legado(self):
        registros = json.loads((RAIZ / "data" / "database.json").read_text(encoding="utf-8"))
        FAKE_DB.colecoes.clear()
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "database.json"
            caminho.write_text(json.dumps(registros), encoding="utf-8")
            total = auth_service.migrar_legado_se_necessario(caminho)
        self.assertEqual(total, len(registros))
        self.assertEqual(len(FAKE_DB.colecoes["usuarios"]), len(registros))
        # Migrar de novo não duplica nada: a coleção já tem dados.
        self.assertEqual(auth_service.migrar_legado_se_necessario(caminho), 0)


class RotasPublicasTest(PortalTestCase):
    def test_home_e_sobre(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/sobre").status_code, 200)

    def test_calculadora_rapida_nao_grava_nada(self):
        resposta = self.client.post("/calcular", data={
            "peso": "70.5", "altura": "1.75", "idade": "25", "sexo": "1",
        })
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("23.02", resposta.get_data(as_text=True))
        self.assertEqual(FAKE_DB.colecoes, {})

    def test_calculadora_rejeita_dados_invalidos(self):
        resposta = self.client.post("/calcular", data={
            "peso": "x", "altura": "1.75", "idade": "25", "sexo": "1",
        })
        self.assertEqual(resposta.status_code, 400)

    def test_rota_math_removida(self):
        self.assertEqual(self.client.get("/math").status_code, 404)


class AutenticacaoTest(PortalTestCase):
    def test_cadastro_login_e_logout(self):
        self.assertEqual(self.cadastrar().status_code, 302)
        resposta = self.entrar()
        self.assertEqual(resposta.status_code, 302)
        self.assertIn("/dashboard", resposta.headers["Location"])

        with self.client.session_transaction() as sessao:
            for chave in ("user_id", "nome", "email", "role"):
                self.assertIn(chave, sessao)
            self.assertEqual(sessao["role"], "user")
            self.assertNotIn("senha_hash", sessao)

        self.client.get("/logout")
        with self.client.session_transaction() as sessao:
            self.assertNotIn("user_id", sessao)

    def test_senha_nunca_fica_em_texto_claro(self):
        self.cadastrar()
        documento = next(iter(FAKE_DB.colecoes["usuarios"].values()))
        self.assertTrue(documento["senha_hash"].startswith("pbkdf2:sha256"))
        self.assertNotIn("senha-forte-1", json.dumps(documento))

    def test_login_com_senha_errada_falha(self):
        self.cadastrar()
        resposta = self.entrar(senha="errada-123")
        self.assertEqual(resposta.status_code, 401)
        self.assertIn("E-mail ou senha incorretos", resposta.get_data(as_text=True))

    def test_cadastro_rejeita_senha_curta_e_email_repetido(self):
        resposta = self.client.post("/register", data={
            "nome": "A", "email": "a@a.com", "idade": "20", "sexo": "1", "altura": "1.8",
            "senha": "curta", "confirmar_senha": "curta",
        })
        self.assertEqual(resposta.status_code, 400)
        self.cadastrar(email="repetido@x.com")
        self.assertEqual(self.cadastrar(email="repetido@x.com").status_code, 400)

    def test_rota_protegida_sem_sessao_retorna_401(self):
        resposta = self.client.get("/dashboard")
        self.assertEqual(resposta.status_code, 401)
        self.assertIn("Acesso restrito", resposta.get_data(as_text=True))

    def test_usuario_comum_nao_acessa_admin(self):
        self.preparar_usuario()
        self.assertEqual(self.client.get("/admin/dashboard").status_code, 403)

    def test_conta_desativada_nao_entra(self):
        self.preparar_usuario()
        self.client.post("/perfil/desativar")
        self.assertEqual(self.entrar().status_code, 401)


class FluxoUsuarioTest(PortalTestCase):
    def test_registro_medicao_com_foto_e_grafico(self):
        self.preparar_usuario()

        resposta = self.client.post("/historico/novo", data={
            "peso": "70,5",
            "periodicidade": "mensal",
            "observacoes": "Medição em jejum pela manhã",
            "foto": (io.BytesIO(PNG_MINIMO), "foto_dezembro.png"),
        }, content_type="multipart/form-data")
        self.assertEqual(resposta.status_code, 302)

        medicoes = list(FAKE_DB.colecoes["historico_medidas"].values())
        self.assertEqual(len(medicoes), 1)
        registro = medicoes[0]
        self.assertEqual(registro["peso"], 70.5)
        # Altura cadastrada no teste: 1,70 m -> 70,5 / 1,70² = 24,39
        self.assertEqual(registro["imc"], 24.39)
        self.assertEqual(registro["classificacao_imc"], "Normal")
        self.assertRegex(registro["url_foto"], r"^uploads/evolucao/usr-001/hist_usr-001_\d{14}_\w{6}\.png$")
        self.assertTrue((settings.UPLOAD_BASE_DIR / "usr-001").exists())
        self.assertTrue((self.pasta_uploads / registro["url_foto"].split("/", 2)[2]).is_file())

        pagina = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn("Medição em jejum pela manhã", pagina)
        self.assertIn("grafico-evolucao", pagina)
        self.assertIn("dados-evolucao", pagina)

    def test_medicao_sem_foto_ou_com_arquivo_falso_e_recusada(self):
        self.preparar_usuario()
        sem_foto = self.client.post("/historico/novo", data={
            "peso": "70", "periodicidade": "mensal",
        }, content_type="multipart/form-data")
        self.assertEqual(sem_foto.status_code, 400)

        arquivo_falso = self.client.post("/historico/novo", data={
            "peso": "70", "periodicidade": "mensal",
            "foto": (io.BytesIO(b"isto nao e uma imagem"), "falsa.png"),
        }, content_type="multipart/form-data")
        self.assertEqual(arquivo_falso.status_code, 400)
        self.assertEqual(FAKE_DB.colecoes.get("historico_medidas", {}), {})

    def test_jpeg_e_webp_aceitos_e_extensao_proibida_recusada(self):
        self.preparar_usuario()
        for nome, conteudo in (("a.jpg", JPEG_MINIMO), ("b.webp", b"RIFF\x00\x00\x00\x00WEBPVP8 ")):
            resposta = self.client.post("/historico/novo", data={
                "peso": "70", "periodicidade": "semanal",
                "foto": (io.BytesIO(conteudo), nome),
            }, content_type="multipart/form-data")
            self.assertEqual(resposta.status_code, 302, nome)

        resposta = self.client.post("/historico/novo", data={
            "peso": "70", "periodicidade": "semanal",
            "foto": (io.BytesIO(PNG_MINIMO), "script.php"),
        }, content_type="multipart/form-data")
        self.assertEqual(resposta.status_code, 400)

    def test_metas_com_linha_de_base_e_progresso(self):
        self.preparar_usuario()
        self.client.post("/historico/novo", data={
            "peso": "80", "periodicidade": "mensal",
            "foto": (io.BytesIO(PNG_MINIMO), "f.png"),
        }, content_type="multipart/form-data")

        self.client.post("/metas", data={
            "titulo": "Chegar a 70 kg", "tipo": "peso", "valor_alvo": "70", "prazo": "2027-02-01",
        })
        meta = next(iter(FAKE_DB.colecoes["metas"].values()))
        self.assertEqual(meta["valor_inicial"], 80.0)

        # Nova medição a 75 kg -> 50% de progresso
        self.client.post("/historico/novo", data={
            "peso": "75", "periodicidade": "mensal",
            "foto": (io.BytesIO(PNG_MINIMO), "g.png"),
        }, content_type="multipart/form-data")
        painel = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn("50% concluído", painel)

        self.client.post(f"/metas/{meta['meta_id']}/concluir")
        self.assertTrue(FAKE_DB.colecoes["metas"][meta["meta_id"]]["concluida"])

        self.client.post(f"/metas/{meta['meta_id']}/excluir")
        self.assertNotIn(meta["meta_id"], FAKE_DB.colecoes["metas"])

    def test_meta_de_outro_usuario_nao_pode_ser_alterada(self):
        self.preparar_usuario("dona@example.com")
        self.client.post("/metas", data={"titulo": "Minha meta", "tipo": "peso", "valor_alvo": "60"})
        meta_id = next(iter(FAKE_DB.colecoes["metas"].values()))["meta_id"]
        self.client.get("/logout")

        self.preparar_usuario("outra@example.com")
        self.assertEqual(self.client.post(f"/metas/{meta_id}/excluir").status_code, 404)
        self.assertIn(meta_id, FAKE_DB.colecoes["metas"])

    def test_perfil_atualiza_dados_e_senha(self):
        self.preparar_usuario()
        resposta = self.client.post("/perfil", data={
            "nome": "Ana Nova", "email": "ana@example.com", "idade": "31", "sexo": "0",
            "altura": "1.68", "senha": "nova-senha-123",
        })
        self.assertEqual(resposta.status_code, 302)
        usuario = auth_service.buscar_usuario("usr-001")
        self.assertEqual(usuario["nome"], "Ana Nova")
        self.assertEqual(usuario["idade"], 31)
        self.assertEqual(self.entrar(senha="nova-senha-123").status_code, 302)

    def test_admin_ve_painel_e_gerencia_usuario(self):
        self.cadastrar(email="admin@example.com")
        auth_service.atualizar_usuario("usr-001", role="admin")
        self.entrar(email="admin@example.com")

        pagina = self.client.get("/admin/dashboard")
        self.assertEqual(pagina.status_code, 200)
        self.assertIn("Painel administrativo", pagina.get_data(as_text=True))

        self.cadastrar(email="comum@example.com")
        self.assertEqual(self.client.post("/admin/usuario/usr-002/status", data={"ativo": "false"}).status_code, 302)
        self.assertFalse(auth_service.buscar_usuario("usr-002", incluir_inativos=True)["ativo"])

        self.assertEqual(self.client.post("/admin/usuario/usr-002/funcao", data={"role": "admin"}).status_code, 302)
        self.assertEqual(auth_service.buscar_usuario("usr-002", incluir_inativos=True)["role"], "admin")

        # O admin não pode remover o próprio papel nem desativar a própria conta.
        self.client.post("/admin/usuario/usr-001/funcao", data={"role": "user"})
        self.assertEqual(auth_service.buscar_usuario("usr-001")["role"], "admin")
        self.client.post("/admin/usuario/usr-001/status", data={"ativo": "false"})
        self.assertTrue(auth_service.buscar_usuario("usr-001")["ativo"])

    def test_admin_cria_usuario(self):
        self.cadastrar(email="root@example.com")
        auth_service.atualizar_usuario("usr-001", role="admin")
        self.entrar(email="root@example.com")

        resposta = self.client.post("/admin/usuario/novo", data={
            "nome": "Novo", "email": "novo@example.com", "idade": "22", "sexo": "1",
            "altura": "1.80", "role": "user", "senha": "senha-do-novo-1",
        })
        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(auth_service.buscar_por_email("novo@example.com")["user_id"], "usr-002")


if __name__ == "__main__":
    unittest.main()
