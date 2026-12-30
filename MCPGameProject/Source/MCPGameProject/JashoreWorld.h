#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "JashoreWorld.generated.h"

class UStaticMeshComponent;

/**
 * Lightweight fallback ground for the native prototype. The editor import
 * script can disable this ground after the generated Jashore FBX is imported.
 */
UCLASS()
class MCPGAMEPROJECT_API AJashoreWorld : public AActor
{
	GENERATED_BODY()

public:
	AJashoreWorld();

	virtual void OnConstruction(const FTransform& Transform) override;
	virtual void BeginPlay() override;

protected:
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Jashore")
	UStaticMeshComponent* GroundMesh;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Jashore")
	bool bCreateFallbackGround = true;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Jashore")
	FVector GroundCenter = FVector(-90000.0f, 45000.0f, -50.0f);

	/** Engine cube is 100 cm; these scales cover the supplied 10.6 x 7.7 km bounds. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Jashore")
	FVector GroundScale = FVector(10600.0f, 7700.0f, 1.0f);

private:
	void ApplyGroundSettings();
};
