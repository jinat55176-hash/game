#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "JashoreGameModeBase.generated.h"

/** Game mode for the Jashore open-world and mission prototype. */
UCLASS()
class MCPGAMEPROJECT_API AJashoreGameModeBase : public AGameModeBase
{
	GENERATED_BODY()

public:
	AJashoreGameModeBase();

	virtual void BeginPlay() override;
	virtual void HandleStartingNewPlayer(APlayerController* NewPlayer) override;

protected:
	UPROPERTY(EditAnywhere, Category = "Jashore")
	bool bSpawnPrototypeWorld = true;
};
