#include "JashoreWorld.h"

#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Components/SceneComponent.h"
#include "UObject/ConstructorHelpers.h"

AJashoreWorld::AJashoreWorld()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));

	GroundMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("FallbackGround"));
	GroundMesh->SetupAttachment(RootComponent);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> CubeAsset(TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (CubeAsset.Succeeded())
	{
		GroundMesh->SetStaticMesh(CubeAsset.Object);
	}
	GroundMesh->SetRelativeLocation(GroundCenter);
	GroundMesh->SetRelativeScale3D(GroundScale);
	GroundMesh->SetCollisionProfileName(TEXT("BlockAll"));
	GroundMesh->SetGenerateOverlapEvents(false);
}

void AJashoreWorld::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	ApplyGroundSettings();
}

void AJashoreWorld::BeginPlay()
{
	Super::BeginPlay();
	ApplyGroundSettings();
}

void AJashoreWorld::ApplyGroundSettings()
{
	if (!GroundMesh)
	{
		return;
	}
	GroundMesh->SetRelativeLocation(GroundCenter);
	GroundMesh->SetRelativeScale3D(GroundScale);
	GroundMesh->SetVisibility(bCreateFallbackGround);
	GroundMesh->SetCollisionEnabled(
		bCreateFallbackGround ? ECollisionEnabled::QueryAndPhysics : ECollisionEnabled::NoCollision);
}
