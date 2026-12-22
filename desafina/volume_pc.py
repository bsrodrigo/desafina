"""O volume do Windows. No modo rapido (exclusivo) o Windows nao aplica o volume dele, entao o Desafina aplica."""
import sys
import threading


class VolumePC:
    def __init__(self, registrar=lambda texto: None):
        self.registrar = registrar
        self.nome = None             # saida escolhida; None e a padrao do Windows
        self.nivel, self.mudo = None, False      # 0 a 1, como aparece no Windows; None se nao deu para ler
        self.ganho = 1.0             # o mesmo volume, em multiplicador do som
        self.na_placa = False        # o aparelho tem volume proprio, que vale ate no modo exclusivo
        self._pedido, self._acorda = None, threading.Event()
        if sys.platform == "win32":
            threading.Thread(target=self._rodar, daemon=True).start()

    def baixar_mic(self, nome, db):
        """So na calibracao: baixa a sensibilidade do microfone no Windows. Devolve quantos dB baixou de verdade."""
        if sys.platform != "win32":
            return 0.0
        try:
            import comtypes
            comtypes.CoInitialize()
            from pycaw.constants import DEVICE_STATE, EDataFlow
            from pycaw.utils import AudioUtilities

            def junto(n):
                return " ".join((n or "").split())
            d = next((x for x in AudioUtilities.GetAllDevices(EDataFlow.eCapture.value, DEVICE_STATE.ACTIVE.value)
                      if junto(x.FriendlyName) == junto(nome)), None)
            if d is None or not d.EndpointVolume.QueryHardwareSupport() & 1:
                return 0.0
            v = d.EndpointVolume
            antes = float(v.GetMasterVolumeLevel())
            v.SetMasterVolumeLevel(max(float(v.GetVolumeRange()[0]), antes - db), None)
            depois = float(v.GetMasterVolumeLevel())
            self.registrar(f"calibracao: microfone no Windows de {antes:.1f} para {depois:.1f} dB")
            return antes - depois
        except Exception as e:
            self.registrar(f"calibracao: {e}")
            return 0.0

    def mudar(self, v):
        self._pedido = max(0.0, min(1.0, float(v)))
        self._acorda.set()

    def fator(self, modo):
        """Quanto o Desafina precisa multiplicar o som para respeitar o volume do PC neste modo."""
        return 1.0 if modo == "WASAPI compartilhado" or self.na_placa else self.ganho

    def _achar(self, util, fluxo, estado):
        if self.nome:
            for d in util.GetAllDevices(fluxo, estado):
                if " ".join((d.FriendlyName or "").split()) == " ".join(self.nome.split()):
                    return d.EndpointVolume
        return util.GetSpeakers().EndpointVolume

    def _rodar(self):
        try:
            import comtypes
            comtypes.CoInitialize()
            from pycaw.constants import DEVICE_STATE, EDataFlow
            from pycaw.utils import AudioUtilities
        except Exception as e:
            self.registrar(f"volume do PC: indisponivel, {e}")
            return
        ligado, volta, falhou = "?", None, False
        vez = 0
        while True:
            try:
                vez += 1
                if self.nome != ligado or volta is None or vez % 25 == 0:      # de vez em quando confere a saida padrao
                    novo = self.nome != ligado or volta is None
                    ligado = self.nome
                    volta = self._achar(AudioUtilities, EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)
                    self.na_placa = bool(volta.QueryHardwareSupport() & 1)
                    if novo:
                        self.registrar(f"volume do PC: {volta.GetMasterVolumeLevelScalar():.0%}, "
                                       f"{volta.GetMasterVolumeLevel():.1f} dB, na placa: {self.na_placa}")
                if self._pedido is not None:
                    v, self._pedido = self._pedido, None
                    volta.SetMasterVolumeLevelScalar(v, None)
                    if v > 0 and volta.GetMute():
                        volta.SetMute(0, None)
                nivel, mudo = float(volta.GetMasterVolumeLevelScalar()), bool(volta.GetMute())
                self.ganho = 0.0 if mudo or nivel < 0.001 else min(1.0, 10 ** (float(volta.GetMasterVolumeLevel()) / 20))
                self.nivel, self.mudo, falhou = nivel, mudo, False
            except Exception as e:       # aparelho desligado, por exemplo
                volta = None
                if not falhou:
                    self.registrar(f"volume do PC: {e}")
                falhou = True
            self._acorda.wait(0.25)
            self._acorda.clear()
