#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "JashoreHUD.generated.h"

/** Native HUD; no external UMG asset is required for the prototype. */
UCLASS()
class MCPGAMEPROJECT_API AJashoreHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void DrawHUD() override;
};
