#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "JashoreMissionMarker.generated.h"

class UPointLightComponent;
class UStaticMeshComponent;

/** Simple world-space beacon for a mission objective. */
UCLASS()
class MCPGAMEPROJECT_API AJashoreMissionMarker : public AActor
{
	GENERATED_BODY()

public:
	AJashoreMissionMarker();

	void SetMarkerState(bool bActive, bool bCompleted);

protected:
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Jashore")
	UStaticMeshComponent* BeaconMesh;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Jashore")
	UPointLightComponent* BeaconLight;
};
