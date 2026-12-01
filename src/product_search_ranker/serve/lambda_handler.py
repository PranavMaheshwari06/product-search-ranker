from mangum import Mangum

from product_search_ranker.serve.app import app

handler = Mangum(app, lifespan="off")
