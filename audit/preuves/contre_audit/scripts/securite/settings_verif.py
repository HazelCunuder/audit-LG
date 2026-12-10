# Réglages de vérification : production simulée mais DEBUG pour éviter la redirection HTTPS,
# et limite de parties par IP activée malgré FAKE_AI (valeur par défaut avec de vraies IA).
from config.settings import *  # noqa
MAX_GAMES_PER_IP_PER_HOUR = 3
