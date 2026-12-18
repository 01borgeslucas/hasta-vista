from .caixa import Caixa
from .generico import Feed, Generico
from .leilojus import LeiloJus
from .spa_json import ExePje, SpaJson
from .superbid import Superbid

CONECTORES = {c.nome: c for c in (Caixa, Superbid, Generico, Feed, LeiloJus, SpaJson, ExePje)}
