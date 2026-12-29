#include "JashoreMissionMarker.h"

#include "Components/PointLightComponent.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "UObject/ConstructorHelpers.h"

AJashoreMissionMarker::AJashoreMissionMarker()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));

	BeaconMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("BeaconMesh"));
	BeaconMesh->SetupAttachment(RootComponent);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> CubeAsset(TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (CubeAsset.Succeeded())
	{
		BeaconMesh->SetStaticMesh(CubeAsset.Object);
	}
	BeaconMesh->SetRelativeLocation(FVector(0.0f, 0.0f, 500.0f));
	BeaconMesh->SetRelativeScale3D(FVector(2.0f, 2.0f, 10.0f));
	BeaconMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	BeaconMesh->SetGenerateOverlapEvents(false);

	BeaconLight = CreateDefaultSubobject<UPointLightComponent>(TEXT("BeaconLight"));
	BeaconLight->SetupAttachment(RootComponent);
	BeaconLight->SetRelativeLocation(FVector(0.0f, 0.0f, 500.0f));
	BeaconLight->SetLightColor(FLinearColor::Green);
	BeaconLight->SetIntensity(3000.0f);
	BeaconLight->SetAttenuationRadius(1500.0f);
}

void AJashoreMissionMarker::SetMarkerState(bool bActive, bool bCompleted)
{
	SetActorHiddenInGame(bCompleted);
	if (BeaconLight)
	{
		BeaconLight->SetLightColor(bActive ? FLinearColor::Yellow : FLinearColor::Green);
		BeaconLight->SetIntensity(bActive ? 10000.0f : 3000.0f);
	}
	if (BeaconMesh)
	{
		BeaconMesh->SetRelativeScale3D(
			bActive ? FVector(3.0f, 3.0f, 15.0f) : FVector(2.0f, 2.0f, 10.0f));
	}
}
