# from fastapi import FastAPI, HTTPException,status
# from pydantic import BaseModel, Field
# app=FastAPI()
# # @app.get("/")
# # def home():
# #     return{
# #         "message":"Welcome to FastAPI"
# #     }

# # @app.get("/about")
# # def about():
# #     return{
# #         "project":"Tomato API Platform",
# #         "purpose":"Multi provider API Gateway"
# #     }

# # @app.get("/teams/{team_id}")
# # def get_team(team_id:int):
# #     return{
# #         "team_id":team_id,
# #         "message":"Team details retrieved"
# #     }

# # @app.get("/models")
# # def get_models(provider:str,limit: int=5):
# #     return{
# #         "provider":provider,
# #         "limit":limit
# #     }

# # class Team(BaseModel):
# #     name: str
# #     budget: float
# #     rpm: int

# # @app.post("/teams")
# # def create_team(team : Team):
# #     return{
# #         "message":"Teams created Successfully",
# #         "team_details": team
# #     }


# ########EXERCISE

# # @app.get("/providers/{provider_id}")
# # def get_providers(provider_id:int):
# #     return{
# #         "provider_id":provider_id,
# #         "message":"Provide id created successfully"
# #     }

# # @app.get("/models")
# # def get_models(provider:str, limit:int=5):
# #     return{
# #         "provider":provider,
# #         "limit":limit
# #     }


# # class Team(BaseModel):
# #     name:str
# #     budget:float
# #     rpm:int

# # @app.post("/teams")
# # def create_teams(team:Team):
# #     return{
# #         "message":"Created Team Successfully",
# #         "team_details":team
# #     }



# @app.get("/providers/{provider_id}")
# def get_provider(provider_id: int):
#     if provider_id<=0:
#         raise HTTPException(
#             status_code=400,
#             detail="Invalid provider ID"
#         )

#     return{
#         "provider_id":provider_id,
#         "message":"Provider found"
#     }

# class Team(BaseModel):
#     name:str
#     budget:float=Field(gt=0)
#     rpm:int=Field(gt=0,le=1000)


# @app.post("/teams",status_code=status.HTTP_201_CREATED)
# def create_teams(team: Team):
#     return{
#         "message":"Created team successfully",
#         "team_details":team
#     }