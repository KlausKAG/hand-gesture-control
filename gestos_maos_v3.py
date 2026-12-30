"""
Controle por gestos de mão em segundo plano (MediaPipe novo / Python 3.14).

Funcionamento:
    INATIVO -> o programa só espera a MÃO FECHADA (segurada por ~1 s).
    ATIVO   -> reconhece os comandos abaixo. Se passar 5 segundos sem nenhum
               comando, volta sozinho para INATIVO.

Comandos (conta indicador, médio, anelar e mindinho; polegar é ignorado):
    1 dedo  -> abre uma aba do Google no Chrome
    2 dedos -> abre o Visual Studio Code
    3 dedos -> abre o Claude (aba nova no Chrome)
    4 dedos -> encerra o programa

Cada gesto só dispara uma vez: para repetir o mesmo comando, mude de gesto
ou tire a mão da câmera e mostre de novo.

Instalação:
    py -m pip install opencv-python mediapipe
"""

import os
import platform
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

# ----------------------------- CONFIGURAÇÕES -----------------------------
CAMERA_INDEX = 0             # troque para 1 se a câmera errada abrir
MOSTRAR_JANELA = True        # False = roda invisível (encerre com 4 dedos)
SOM_DE_AVISO = True          # bipe ao ativar/desativar (só Windows)
SEGUNDOS_PARA_CONFIRMAR = 0.8  # tempo segurando o gesto para valer
SEGUNDOS_INATIVIDADE = 5.0   # sem comandos por este tempo -> volta a INATIVO
FPS_MAXIMO = 15              # limita o uso de CPU/bateria
URL_GOOGLE = "https://www.google.com"
URL_CLAUDE = "https://claude.ai/new"
MODELO_PATH = Path(__file__).resolve().parent / "hand_landmarker.task"
MODELO_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)
# -------------------------------------------------------------------------

SISTEMA = platform.system()

INATIVO, ATIVO = "INATIVO", "ATIVO"
SAIR = "__SAIR__"

# (ponta, articulação PIP): indicador, médio, anelar, mindinho
DEDOS = [(8, 6), (12, 10), (16, 14), (20, 18)]
PULSO = 0

CONEXOES = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]


# ------------------------------- MODELO ----------------------------------
def garantir_modelo():
    if MODELO_PATH.exists():
        return True
    print("Baixando o modelo da mão (só na primeira vez)...")
    try:
        urllib.request.urlretrieve(MODELO_URL, MODELO_PATH)
        return True
    except Exception as e:
        print(f"Não foi possível baixar o modelo: {e}")
        print(f"Baixe em:\n{MODELO_URL}\ne salve como:\n{MODELO_PATH}")
        return False


# ------------------------------- GESTOS ----------------------------------
def _dist(a, b):
    return ((a.x - b.x) ** 2 + (a.y - b.y) ** 2) ** 0.5


def contar_dedos(landmarks):
    """Dedos levantados (sem o polegar). 0 = mão fechada."""
    pulso = landmarks[PULSO]
    total = 0
    for ponta, pip in DEDOS:
        if _dist(landmarks[ponta], pulso) > _dist(landmarks[pip], pulso) * 1.08:
            total += 1
    return total


def desenhar_mao(frame, landmarks):
    h, w = frame.shape[:2]
    pontos = [(int(p.x * w), int(p.y * h)) for p in landmarks]
    for a, b in CONEXOES:
        cv2.line(frame, pontos[a], pontos[b], (0, 255, 0), 2)
    for p in pontos:
        cv2.circle(frame, p, 4, (0, 0, 255), -1)


# -------------------------------- AÇÕES ----------------------------------
def abrir_url_no_chrome(url):
    """Abre a URL numa aba do Chrome (reaproveita a janela se já estiver aberta)."""
    if SISTEMA == "Windows":
        subprocess.Popen(["cmd", "/c", "start", "", "chrome", url])
    elif SISTEMA == "Darwin":
        subprocess.Popen(["open", "-a", "Google Chrome", url])
    else:
        subprocess.Popen(["google-chrome", url])


def acao_google():
    try:
        abrir_url_no_chrome(URL_GOOGLE)
        return "Abrindo Google"
    except Exception as e:
        return f"Erro ao abrir Google: {e}"


def acao_vscode():
    try:
        if SISTEMA == "Windows":
            caminho = shutil.which("code")
            if caminho:
                subprocess.Popen(["cmd", "/c", "code"])
            else:
                exe = (Path(os.environ.get("LOCALAPPDATA", ""))
                       / "Programs" / "Microsoft VS Code" / "Code.exe")
                subprocess.Popen([str(exe)])
        elif SISTEMA == "Darwin":
            subprocess.Popen(["open", "-a", "Visual Studio Code"])
        else:
            subprocess.Popen(["code"])
        return "Abrindo VS Code"
    except Exception as e:
        return f"Erro ao abrir VS Code: {e}"


def acao_claude():
    """Abre o app do Claude no computador. Se não achar, cai no navegador."""
    try:
        if SISTEMA == "Windows":
            try:
                os.startfile("claude://")  # protocolo registrado pelo app
                return "Abrindo Claude"
            except OSError:
                pass
            base = Path(os.environ.get("LOCALAPPDATA", ""))
            for exe in (
                base / "AnthropicClaude" / "claude.exe",
                base / "Programs" / "Claude" / "Claude.exe",
                base / "Programs" / "claude" / "Claude.exe",
            ):
                if exe.exists():
                    subprocess.Popen([str(exe)])
                    return "Abrindo Claude"
        elif SISTEMA == "Darwin":
            subprocess.run(["open", "-a", "Claude"], check=True)
            return "Abrindo Claude"
        # não encontrou o app: abre no navegador
        abrir_url_no_chrome(URL_CLAUDE)
        return "App nao encontrado - abrindo no navegador"
    except Exception as e:
        return f"Erro ao abrir Claude: {e}"


def acao_sair():
    return SAIR


# Gesto (número de dedos) -> ação. Para mudar o que cada gesto faz, edite aqui.
ACOES = {
    1: acao_google,
    2: acao_vscode,
    3: acao_claude,
    4: acao_sair,
}


def bip(freq, ms):
    if SOM_DE_AVISO and SISTEMA == "Windows":
        try:
            import winsound
            winsound.Beep(freq, ms)
        except Exception:
            pass


# --------------------------------- MAIN ----------------------------------
def main():
    if not garantir_modelo():
        return

    opcoes = vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(MODELO_PATH)),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=1,
        min_hand_detection_confidence=0.7,
        min_tracking_confidence=0.6,
    )

    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        print("Não foi possível abrir a câmera.")
        return
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    estado = INATIVO
    ultima_atividade = 0.0
    gesto_atual = None
    gesto_desde = 0.0
    ja_disparou = False
    mensagem = ""
    mensagem_ate = 0.0
    inicio = time.time()
    ultimo_ts = -1
    intervalo = 1.0 / FPS_MAXIMO
    rodando = True

    print("Programa iniciado. Feche a mão para ativar.")

    try:
        with vision.HandLandmarker.create_from_options(opcoes) as detector:
            while rodando:
                t0 = time.time()
                ok, frame = cap.read()
                if not ok:
                    print("Falha ao ler a câmera.")
                    break

                frame = cv2.flip(frame, 1)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                imagem = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

                ts = int((time.time() - inicio) * 1000)
                if ts <= ultimo_ts:
                    ts = ultimo_ts + 1
                ultimo_ts = ts
                resultado = detector.detect_for_video(imagem, ts)

                gesto = None
                if resultado.hand_landmarks:
                    mao = resultado.hand_landmarks[0]
                    if MOSTRAR_JANELA:
                        desenhar_mao(frame, mao)
                    gesto = contar_dedos(mao)

                agora = time.time()

                # Acompanha há quanto tempo o gesto atual está sendo mantido
                if gesto != gesto_atual:
                    gesto_atual = gesto
                    gesto_desde = agora
                    ja_disparou = False

                confirmado = (
                    gesto_atual is not None
                    and not ja_disparou
                    and agora - gesto_desde >= SEGUNDOS_PARA_CONFIRMAR
                )

                if confirmado:
                    ja_disparou = True
                    if estado == INATIVO:
                        if gesto_atual == 0:  # mão fechada ativa
                            estado = ATIVO
                            ultima_atividade = agora
                            mensagem = "ATIVADO"
                            mensagem_ate = agora + 2
                            print(mensagem)
                            bip(1000, 120)
                    else:
                        if gesto_atual in ACOES:
                            resposta = ACOES[gesto_atual]()
                            ultima_atividade = agora
                            if resposta == SAIR:
                                print("Encerrando.")
                                rodando = False
                            else:
                                mensagem = resposta
                                mensagem_ate = agora + 3
                                print(mensagem)

                # Volta para INATIVO após o tempo sem comandos
                if estado == ATIVO and agora - ultima_atividade > SEGUNDOS_INATIVIDADE:
                    estado = INATIVO
                    mensagem = "INATIVO - feche a mao para ativar"
                    mensagem_ate = agora + 3
                    print("Voltou para INATIVO")
                    bip(500, 120)

                if MOSTRAR_JANELA:
                    if gesto is None:
                        texto = "Nenhuma mao"
                    elif gesto == 0:
                        texto = "Mao fechada"
                    else:
                        texto = f"{gesto} dedo(s)"
                    cv2.putText(frame, f"Gesto: {texto}", (10, 30),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
                    cor = (0, 200, 0) if estado == ATIVO else (0, 0, 255)
                    info = f"Estado: {estado}"
                    if estado == ATIVO:
                        restante = max(0.0, SEGUNDOS_INATIVIDADE - (agora - ultima_atividade))
                        info += f" ({restante:.1f}s)"
                    cv2.putText(frame, info, (10, 60),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, cor, 2)
                    if agora < mensagem_ate:
                        cv2.putText(frame, mensagem, (10, frame.shape[0] - 15),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
                    cv2.imshow("Controle por gestos (q para sair)", frame)
                    if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                        break

                # limita o FPS para economizar CPU
                gasto = time.time() - t0
                if gasto < intervalo:
                    time.sleep(intervalo - gasto)
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
