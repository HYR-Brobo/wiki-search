import os
from typing import Protocol


class Embedder(Protocol):
    model_name: str
    def embed_passages(self,texts:list[str])->list[list[float]]: ...
    def embed_query(self,text:str)->list[float]: ...


class FastEmbedProvider:
    model = None

    def __init__(self,c):
        self.c = c
        self.model_name = c.embedding_model

    def run(self,texts,prefix):
        if self.model is None:
            os.environ.update(HF_HOME=str(self.c.data/'hf'),HF_HUB_DISABLE_TELEMETRY='1',
                              HF_HUB_DISABLE_XET='1',TOKENIZERS_PARALLELISM='false')
            from fastembed import TextEmbedding
            from fastembed.common.model_description import ModelSource, PoolingType
            if self.model_name=='intfloat/multilingual-e5-small' and not any(
                    m['model']==self.model_name for m in TextEmbedding.list_supported_models()):
                TextEmbedding.add_custom_model(model=self.model_name,pooling=PoolingType.MEAN,
                    normalization=True,sources=ModelSource(hf=self.model_name),dim=384,
                    model_file='onnx/model_qint8_avx512_vnni.onnx')
            self.model = TextEmbedding(model_name=self.model_name,threads=self.c.threads,
                                       cache_dir=str(self.c.data/'models'))
        if 'e5' in self.model_name.lower():
            texts = [prefix+t for t in texts]
        return [v.tolist() for v in self.model.embed(texts,batch_size=self.c.batch_size)]

    def embed_passages(self,texts):
        return self.run(texts,'passage: ')

    def embed_query(self,text):
        return self.run([text],'query: ')[0]
