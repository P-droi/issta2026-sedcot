#include<stdio.h>
int main()
{
	int n,k,d[100],a[100][100],s[100]={},i,j,c=0;

	scanf("%d%d",&n,&k);
	for(i=0;i<k;i++){
		scanf("%d",&d[i]);
		for(j=0;j<d[i];j++)
			scanf("%d",&a[i][j]);
	}
	for(i=0;i<k;i++)
		for(j=0;j<d[i];j++)
			s[a[i][j]-1]=1;
	for(i=0;i<n;i++)
		if(s[i]==0)
			c++;
	printf("%d",c);
	return 0;
}