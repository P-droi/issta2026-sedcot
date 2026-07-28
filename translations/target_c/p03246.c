#include <stdio.h>
#include <stdlib.h>
#define ll long long
#define max(p,q)((p)>(q)?(p):(q))
int downll(const void*a, const void*b){return*(ll*)a<*(ll*)b?1:*(ll*)a>*(ll*)b?-1:0;}
void sortdown(ll*a,int n){qsort(a,n,sizeof(ll),downll);}

ll a[100010];
ll b[100010];
int main(){
	int n;
	scanf("%d",&n);
	for(int i=0;i<n;i++){
		int t;
		scanf("%d",&t);
		if(i%2)b[t]+=2e5;
		else a[t]+=2e5;
	}
	for(int i=0;i<100005;i++){
		a[i]+=i;
		b[i]+=i;
	}
	sortdown(a,100003);
	sortdown(b,100003);
	if(a[0]%200000!=b[0]%200000){
		printf("%d",n-a[0]/200000-b[0]/200000);
	}else{
		int a1=a[1]/200000,b1=b[1]/200000;
		printf("%d",n-a[0]/200000-max(a1,b1));
	}
}
